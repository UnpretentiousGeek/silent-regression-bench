import os
import sys
import threading
from http.server import ThreadingHTTPServer

from api import Handler
from recovery import reconciler_loop
from storage import init_db

def main() -> None:
    init_db()
    threading.Thread(target=reconciler_loop, daemon=True).start()
    port = int(os.environ.get("PORT", "8000"))
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.daemon_threads = True
    print(f"payment service listening on {port}", file=sys.stderr, flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
