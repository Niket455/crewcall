-- Runs once, when the Postgres volume is first created. pytest uses this database and wipes it
-- on every run, so dev data in `crewcall` is never touched by tests.
CREATE DATABASE crewcall_test;
