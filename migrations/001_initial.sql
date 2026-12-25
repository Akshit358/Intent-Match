create schema if not exists extensions;
create extension if not exists vector with schema extensions;
set search_path = public, extensions;

CREATE TABLE feed_state (
	id SERIAL NOT NULL, 
	started_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	summary JSON, 
	PRIMARY KEY (id)
);

CREATE TABLE jobs (
	id UUID NOT NULL, 
	title VARCHAR(256) NOT NULL, 
	company VARCHAR(256) NOT NULL, 
	description TEXT NOT NULL, 
	location VARCHAR(128) NOT NULL, 
	experience_years_max INTEGER, 
	remote_policy VARCHAR(64) NOT NULL, 
	industry VARCHAR(128), 
	tech_stack TEXT NOT NULL, 
	source VARCHAR(32) NOT NULL, 
	source_id VARCHAR(128) NOT NULL, 
	url TEXT, 
	posted_on DATE, 
	salary VARCHAR(128), 
	city VARCHAR(64), 
	level VARCHAR(16) NOT NULL, 
	industries TEXT NOT NULL, 
	citizens_only BOOLEAN NOT NULL, 
	active BOOLEAN DEFAULT 'true' NOT NULL, 
	content_hash VARCHAR(64) DEFAULT '' NOT NULL, 
	needs JSON NOT NULL, 
	embedding VECTOR(384) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_jobs_source UNIQUE (source, source_id)
);

CREATE INDEX ix_jobs_city ON jobs (city);

CREATE INDEX ix_jobs_location ON jobs (location);

CREATE INDEX ix_jobs_title ON jobs (title);

CREATE TABLE users (
	id UUID NOT NULL, 
	email VARCHAR(254) NOT NULL, 
	password_hash VARCHAR(128) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (email)
);

CREATE TABLE application_kits (
	user_id UUID NOT NULL, 
	job_id UUID NOT NULL, 
	content JSON NOT NULL, 
	PRIMARY KEY (user_id, job_id), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE, 
	FOREIGN KEY(job_id) REFERENCES jobs (id) ON DELETE CASCADE
);

CREATE TABLE job_requirements (
	job_id UUID NOT NULL, 
	position INTEGER NOT NULL, 
	kind VARCHAR(8) NOT NULL, 
	text TEXT NOT NULL, 
	embedding VECTOR(384) NOT NULL, 
	PRIMARY KEY (job_id, position), 
	FOREIGN KEY(job_id) REFERENCES jobs (id) ON DELETE CASCADE
);

CREATE TABLE resumes (
	user_id UUID NOT NULL, 
	filename VARCHAR(200) NOT NULL, 
	text TEXT NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (user_id), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE TABLE saved_jobs (
	user_id UUID NOT NULL, 
	job_id UUID NOT NULL, 
	status VARCHAR(16) NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (user_id, job_id), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE, 
	FOREIGN KEY(job_id) REFERENCES jobs (id) ON DELETE CASCADE
);

CREATE TABLE saved_searches (
	id UUID NOT NULL, 
	user_id UUID NOT NULL, 
	query TEXT NOT NULL, 
	last_checked_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE INDEX ix_saved_searches_user_id ON saved_searches (user_id);

create index ix_jobs_embedding_hnsw on jobs using hnsw (embedding vector_cosine_ops) with (m = 16, ef_construction = 64);

-- Supabase puts tables in 'public' on a web API. Close these: only the app's own connection may use them.
alter table feed_state enable row level security;
alter table jobs enable row level security;
alter table users enable row level security;
alter table application_kits enable row level security;
alter table job_requirements enable row level security;
alter table resumes enable row level security;
alter table saved_jobs enable row level security;
alter table saved_searches enable row level security;
do $$ begin
  if exists (select from pg_roles where rolname = 'anon') then
    revoke all on feed_state, jobs, users, application_kits, job_requirements, resumes, saved_jobs, saved_searches from anon, authenticated;
  end if;
end $$;
