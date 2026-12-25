-- Lets people set a new password with the reset code they were given at sign-up.
alter table public.users add column if not exists reset_code_hash varchar(64);
