# Serialize reads with ledger commits, including worker and webhook writes.
finalize = invalidate_after(finalize)
if "finalize_refund" in globals():
    finalize_refund = invalidate_after(finalize_refund)
else:
    create_refund = invalidate_after(create_refund)
