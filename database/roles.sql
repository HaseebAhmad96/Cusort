-- Executed only during initialization of the local PostgreSQL volume.
\getenv reader_password CUSORT_READER_PASSWORD
CREATE ROLE cusort_reader LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS
    PASSWORD :'reader_password';
