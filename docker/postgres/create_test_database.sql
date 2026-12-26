-- Postgres runs this file once, when its volume is new. The tests use this database and never the one
-- of the running service.
CREATE DATABASE seatrush_test;
