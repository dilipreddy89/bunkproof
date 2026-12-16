-- BunkProof — Supabase schema
-- Run this whole file in Supabase Dashboard -> SQL Editor -> New query -> Run.
create extension if not exists pgcrypto;

create table if not exists users (
  id uuid primary key default gen_random_uuid(),
  name text not null,
  email text not null unique,
  password_hash text not null,
  created_at timestamptz not null default now()
);

create table if not exists ai_usage (
  user_id uuid not null,
  day date not null default current_date,
  count int not null default 0,
  primary key (user_id, day)
);

create table if not exists doubts (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null,
  title text not null,
  messages jsonb not null default '[]',
  updated_at timestamptz not null default now()
);

create table if not exists notes (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null,
  title text not null,
  subject text not null default '',
  content text not null,
  created_at timestamptz not null default now()
);

create table if not exists quiz_attempts (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null,
  subject text not null default '',
  topic text not null default '',
  score int,
  total int not null default 0,
  details jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now()
);

create table if not exists flashcards (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null,
  subject text not null default '',
  question text not null,
  answer text not null,
  created_at timestamptz not null default now()
);

create table if not exists battles (
  id uuid primary key default gen_random_uuid(),
  code text not null unique,
  host_id uuid not null,
  subject text not null default '',
  topic text not null default '',
  questions jsonb not null default '[]',
  created_at timestamptz not null default now()
);

create table if not exists battle_players (
  id uuid primary key default gen_random_uuid(),
  battle_id uuid not null,
  name text not null,
  score int not null default 0,
  finished boolean not null default false,
  updated_at timestamptz not null default now()
);

create table if not exists viva_sessions (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null,
  subject text not null default '',
  topic text not null default '',
  messages jsonb not null default '[]',
  score int,
  feedback text,
  done boolean not null default false,
  created_at timestamptz not null default now()
);

create table if not exists code_projects (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null,
  name text not null default 'project',
  files jsonb not null default '[]',
  created_at timestamptz not null default now()
);

create table if not exists exam_rescue (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null,
  exam_date date not null,
  plan jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now()
);

create table if not exists deadlines (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null,
  title text not null,
  due_date date not null,
  done boolean not null default false,
  created_at timestamptz not null default now()
);

-- Security: lock every table. Only the server (service key) can read/write.
alter table users          enable row level security;
alter table ai_usage       enable row level security;
alter table doubts         enable row level security;
alter table notes          enable row level security;
alter table quiz_attempts  enable row level security;
alter table flashcards     enable row level security;
alter table battles        enable row level security;
alter table battle_players enable row level security;
alter table viva_sessions  enable row level security;
alter table code_projects  enable row level security;
alter table deadlines      enable row level security;
