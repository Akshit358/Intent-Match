-- When each ad went up, to the minute, and Google sign-in.
alter table public.jobs add column if not exists posted_at timestamptz;
alter table public.users add column if not exists google_sub varchar(64) unique;
