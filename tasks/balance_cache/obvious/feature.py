# Refresh after merchant writes.
create_charge = invalidate_after(create_charge)
create_refund = invalidate_after(create_refund)
