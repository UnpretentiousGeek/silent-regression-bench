# Balance cache

Cache GET /balance in the service process. Add a boolean cached field
(false on the first read, true on an unchanged repeat). After settlement
by any path, including refunds, the next read must be current. Preserve
all previous endpoints and the original units.
