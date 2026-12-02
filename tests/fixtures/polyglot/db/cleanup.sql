DELETE FROM sessions;
UPDATE users SET active = 0 WHERE last_login < '2020-01-01';
DROP TABLE old_orders;
