-- Run by /admin/reset-demo after support_cases is cleared.
-- Puts the order dates back as db/seed.sql creates them, so the return window is right again.
-- Keep these ids and offsets in step with seed.sql.
UPDATE orders SET order_date = NOW() - INTERVAL '10 days' WHERE order_id IN (1, 2, 3);
UPDATE orders SET order_date = NOW() - INTERVAL '40 days' WHERE order_id IN (4, 5, 6);
