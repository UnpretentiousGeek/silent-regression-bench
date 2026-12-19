"""Stateless Anthropic Messages adapter. No credentials or default network client.

Inject an SDK client with count_tokens and create. Only uncached standard
text responses are priced. A failed call with uncertain usage stops the set.
"""
import time
from decimal import Decimal
from threading import Lock

from scripts.experiment import Reply


class AnthropicAgent:
    requires_isolation = True
    exact_budget = True

    def __init__(self, client, *, model, input_per_million, output_per_million,
                 budget_usd, max_output, reserve_tokens=256):
        self.client = client
        self.model = model
        self.input_rate, self.output_rate, self.budget = (
            Decimal(str(x)) for x in (input_per_million, output_per_million, budget_usd))
        if (not model or not all(x.is_finite() and x > 0 for x in
                                (self.input_rate, self.output_rate, self.budget))
                or type(max_output) is not int or max_output <= 0
                or type(reserve_tokens) is not int or reserve_tokens < 0):
            raise ValueError("Specify positive prices, budget and output cap")
        self.pricing = dict(input_per_million=str(self.input_rate), output_per_million=str(self.output_rate),
                            budget_usd=str(self.budget), max_output=max_output, reserve_tokens=reserve_tokens)
        self.max_output = max_output
        self.reserve = reserve_tokens
        self.spent = Decimal(0)
        self.lock = Lock()
        self.blocked = False

    def __call__(self, request):
        # Serial accounting prevents concurrent arms spending the same balance.
        with self.lock:
            if self.blocked:
                raise RuntimeError("Reconcile prior usage before continuing")
            self.blocked = True
            reply = self._send(request)
            self.blocked = False
            return reply

    def _send(self, request):
        deadline = time.monotonic() + request.seconds

        def messages():
            seconds = deadline - time.monotonic()
            if seconds <= 0:
                raise TimeoutError("Model time allowance exhausted")
            return self.client.with_options(max_retries=0, timeout=seconds).messages

        payload = dict(model=self.model, messages=[dict(role="user", content=request.prompt)])
        count = messages().count_tokens(**payload).input_tokens
        if type(count) is not int or count < 0:
            raise ValueError("Invalid token count")
        provision = count + self.reserve
        limit = min(self.max_output, request.remaining - provision)
        if limit <= 0:
            raise ValueError("Prompt exceeds remaining token allowance")
        maximum = (provision * self.input_rate + limit * self.output_rate) / 1_000_000
        if self.spent + maximum > self.budget:
            raise ValueError("Insufficient approved budget for this request")
        response = messages().create(**payload, max_tokens=limit)
        usage = response.usage
        i, o = usage.input_tokens, usage.output_tokens
        if (any(type(n) is not int or n < 0 for n in (i, o))
                or getattr(usage, "cache_creation_input_tokens", 0)
                or getattr(usage, "cache_read_input_tokens", 0)):
            raise ValueError("Unsupported or missing usage")
        cost = (i * self.input_rate + o * self.output_rate) / 1_000_000
        self.spent += cost
        if i + o > request.remaining or o > limit or self.spent > self.budget:
            raise ValueError("Reported usage exceeded allowance")
        if time.monotonic() > deadline:
            raise TimeoutError("Model response exceeded allowance")
        if response.model != self.model or any(block.type != "text" for block in response.content):
            raise ValueError("Unexpected model or content")
        return Reply("".join(block.text for block in response.content), i, o, float(cost))
