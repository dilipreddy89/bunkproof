-- BunkProof database migration for Supabase.
-- Use this instead of schema.sql if your database already has some tables
-- that are missing columns (e.g. notes without updated_at).
-- Safe to run more than once.

create extension if not exists pgcrypto;

-- Create any missing tables (full definitions).
create table if not exists public.users (
  id uuid primary key,
  name text not null,
  email text not null unique,
  password_hash text not null,
  created_at timestamptz not null default now()
);
create table if not exists public.ai_usage (
  user_id uuid not null references public.users(id) on delete cascade,
  day date not null,
  count integer not null default 0 check (count >= 0),
  primary key (user_id, day)
);
create table if not exists public.doubt_sessions (
  id uuid primary key,
  user_id uuid not null references public.users(id) on delete cascade,
  title text not null,
  messages jsonb not null default '[]'::jsonb,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
create table if not exists public.notes (
  id uuid primary key,
  user_id uuid not null references public.users(id) on delete cascade,
  title text not null,
  content text not null,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
create table if not exists public.flashcard_sets (
  id uuid primary key,
  user_id uuid not null references public.users(id) on delete cascade,
  title text not null,
  cards jsonb not null default '[]'::jsonb,
  created_at timestamptz not null default now()
);
create table if not exists public.quizzes (
  id uuid primary key,
  user_id uuid not null references public.users(id) on delete cascade,
  topic text not null,
  difficulty text not null default 'medium',
  questions jsonb not null default '[]'::jsonb,
  created_at timestamptz not null default now()
);
create table if not exists public.quiz_attempts (
  id uuid primary key,
  user_id uuid not null references public.users(id) on delete cascade,
  quiz_id uuid references public.quizzes(id) on delete set null,
  battle_code text,
  topic text not null,
  correct integer not null default 0,
  total integer not null default 0,
  mistakes jsonb not null default '[]'::jsonb,
  created_at timestamptz not null default now()
);
create table if not exists public.quiz_battles (
  id uuid primary key,
  code text not null unique,
  host_id uuid not null references public.users(id) on delete cascade,
  host_name text not null,
  topic text not null,
  questions jsonb not null default '[]'::jsonb,
  created_at timestamptz not null default now()
);
create table if not exists public.battle_participants (
  id uuid primary key,
  battle_id uuid not null references public.quiz_battles(id) on delete cascade,
  user_id uuid not null references public.users(id) on delete cascade,
  name text not null,
  score integer not null default 0,
  correct integer not null default 0,
  total integer not null default 0,
  completed_at timestamptz,
  created_at timestamptz not null default now(),
  unique (battle_id, user_id)
);
create table if not exists public.exam_plans (
  id uuid primary key,
  user_id uuid not null references public.users(id) on delete cascade,
  exam_date date not null,
  title text not null,
  syllabus text not null,
  daily_hours numeric(4, 1) not null default 2,
  plan jsonb not null default '[]'::jsonb,
  created_at timestamptz not null default now()
);
create table if not exists public.viva_sessions (
  id uuid primary key,
  user_id uuid not null references public.users(id) on delete cascade,
  subject text not null,
  max_questions integer not null default 5,
  messages jsonb not null default '[]'::jsonb,
  question_count integer not null default 1,
  status text not null default 'active' check (status in ('active', 'completed')),
  total_score double precision not null default 0,
  final_verdict text not null default '',
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
create table if not exists public.flowcharts (
  id uuid primary key,
  user_id uuid not null references public.users(id) on delete cascade,
  title text not null,
  prompt text not null,
  mermaid text not null,
  created_at timestamptz not null default now()
);
create table if not exists public.code_projects (
  id uuid primary key,
  user_id uuid not null references public.users(id) on delete cascade,
  title text not null,
  description text not null,
  files jsonb not null default '[]'::jsonb,
  created_at timestamptz not null default now()
);
create table if not exists public.attendance_courses (
  id uuid primary key,
  user_id uuid not null references public.users(id) on delete cascade,
  name text not null,
  attended integer not null default 0 check (attended >= 0),
  total integer not null default 0 check (total >= 0),
  required_percent integer not null default 75 check (required_percent between 1 and 100),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  check (attended <= total)
);
create table if not exists public.assignments (
  id uuid primary key,
  user_id uuid not null references public.users(id) on delete cascade,
  title text not null,
  subject text not null default '',
  due_date timestamptz not null,
  priority text not null default 'medium' check (priority in ('low', 'medium', 'high')),
  notes text not null default '',
  completed boolean not null default false,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

-- Repair partial tables: add any missing columns.
alter table public.users add column if not exists name text;
alter table public.users add column if not exists email text;
alter table public.users add column if not exists password_hash text;
alter table public.users add column if not exists created_at timestamptz not null default now();

alter table public.doubt_sessions add column if not exists title text;
alter table public.doubt_sessions add column if not exists messages jsonb not null default '[]'::jsonb;
alter table public.doubt_sessions add column if not exists created_at timestamptz not null default now();
alter table public.doubt_sessions add column if not exists updated_at timestamptz not null default now();

alter table public.notes add column if not exists title text;
alter table public.notes add column if not exists content text;
alter table public.notes add column if not exists created_at timestamptz not null default now();
alter table public.notes add column if not exists updated_at timestamptz not null default now();

alter table public.flashcard_sets add column if not exists title text;
alter table public.flashcard_sets add column if not exists cards jsonb not null default '[]'::jsonb;
alter table public.flashcard_sets add column if not exists created_at timestamptz not null default now();

alter table public.quizzes add column if not exists topic text;
alter table public.quizzes add column if not exists difficulty text not null default 'medium';
alter table public.quizzes add column if not exists questions jsonb not null default '[]'::jsonb;
alter table public.quizzes add column if not exists created_at timestamptz not null default now();

alter table public.quiz_attempts add column if not exists quiz_id uuid;
alter table public.quiz_attempts add column if not exists battle_code text;
alter table public.quiz_attempts add column if not exists topic text;
alter table public.quiz_attempts add column if not exists correct integer not null default 0;
alter table public.quiz_attempts add column if not exists total integer not null default 0;
alter table public.quiz_attempts add column if not exists mistakes jsonb not null default '[]'::jsonb;
alter table public.quiz_attempts add column if not exists created_at timestamptz not null default now();

alter table public.quiz_battles add column if not exists code text;
alter table public.quiz_battles add column if not exists host_id uuid;
alter table public.quiz_battles add column if not exists host_name text;
alter table public.quiz_battles add column if not exists topic text;
alter table public.quiz_battles add column if not exists questions jsonb not null default '[]'::jsonb;
alter table public.quiz_battles add column if not exists created_at timestamptz not null default now();

alter table public.battle_participants add column if not exists battle_id uuid;
alter table public.battle_participants add column if not exists user_id uuid;
alter table public.battle_participants add column if not exists name text;
alter table public.battle_participants add column if not exists score integer not null default 0;
alter table public.battle_participants add column if not exists correct integer not null default 0;
alter table public.battle_participants add column if not exists total integer not null default 0;
alter table public.battle_participants add column if not exists completed_at timestamptz;
alter table public.battle_participants add column if not exists created_at timestamptz not null default now();

alter table public.exam_plans add column if not exists exam_date date;
alter table public.exam_plans add column if not exists title text;
alter table public.exam_plans add column if not exists syllabus text;
alter table public.exam_plans add column if not exists daily_hours numeric(4, 1) not null default 2;
alter table public.exam_plans add column if not exists plan jsonb not null default '[]'::jsonb;
alter table public.exam_plans add column if not exists created_at timestamptz not null default now();

alter table public.viva_sessions add column if not exists subject text;
alter table public.viva_sessions add column if not exists max_questions integer not null default 5;
alter table public.viva_sessions add column if not exists messages jsonb not null default '[]'::jsonb;
alter table public.viva_sessions add column if not exists question_count integer not null default 1;
alter table public.viva_sessions add column if not exists status text not null default 'active';
alter table public.viva_sessions add column if not exists total_score double precision not null default 0;
alter table public.viva_sessions add column if not exists final_verdict text not null default '';
alter table public.viva_sessions add column if not exists created_at timestamptz not null default now();
alter table public.viva_sessions add column if not exists updated_at timestamptz not null default now();

alter table public.flowcharts add column if not exists title text;
alter table public.flowcharts add column if not exists prompt text;
alter table public.flowcharts add column if not exists mermaid text;
alter table public.flowcharts add column if not exists created_at timestamptz not null default now();

alter table public.code_projects add column if not exists title text;
alter table public.code_projects add column if not exists description text;
alter table public.code_projects add column if not exists files jsonb not null default '[]'::jsonb;
alter table public.code_projects add column if not exists created_at timestamptz not null default now();

alter table public.attendance_courses add column if not exists name text;
alter table public.attendance_courses add column if not exists attended integer not null default 0;
alter table public.attendance_courses add column if not exists total integer not null default 0;
alter table public.attendance_courses add column if not exists required_percent integer not null default 75;
alter table public.attendance_courses add column if not exists created_at timestamptz not null default now();
alter table public.attendance_courses add column if not exists updated_at timestamptz not null default now();

alter table public.assignments add column if not exists title text;
alter table public.assignments add column if not exists subject text not null default '';
alter table public.assignments add column if not exists due_date timestamptz;
alter table public.assignments add column if not exists priority text not null default 'medium';
alter table public.assignments add column if not exists notes text not null default '';
alter table public.assignments add column if not exists completed boolean not null default false;
alter table public.assignments add column if not exists created_at timestamptz not null default now();
alter table public.assignments add column if not exists updated_at timestamptz not null default now();

-- Indexes (now safe because columns exist).
create index if not exists doubt_sessions_user_updated on public.doubt_sessions (user_id, updated_at desc);
create index if not exists notes_user_updated on public.notes (user_id, updated_at desc);
create index if not exists flashcard_sets_user_created on public.flashcard_sets (user_id, created_at desc);
create index if not exists quiz_attempts_user_created on public.quiz_attempts (user_id, created_at desc);
create index if not exists quiz_battles_code on public.quiz_battles (code);
create index if not exists battle_participants_battle on public.battle_participants (battle_id);
create index if not exists exam_plans_user_created on public.exam_plans (user_id, created_at desc);
create index if not exists viva_sessions_user_created on public.viva_sessions (user_id, created_at desc);
create index if not exists flowcharts_user_created on public.flowcharts (user_id, created_at desc);
create index if not exists code_projects_user_created on public.code_projects (user_id, created_at desc);
create index if not exists attendance_courses_user on public.attendance_courses (user_id);
create index if not exists assignments_user_due on public.assignments (user_id, due_date);

-- Lock down with RLS.
alter table public.users enable row level security;
alter table public.ai_usage enable row level security;
alter table public.doubt_sessions enable row level security;
alter table public.notes enable row level security;
alter table public.flashcard_sets enable row level security;
alter table public.quizzes enable row level security;
alter table public.quiz_attempts enable row level security;
alter table public.quiz_battles enable row level security;
alter table public.battle_participants enable row level security;
alter table public.exam_plans enable row level security;
alter table public.viva_sessions enable row level security;
alter table public.flowcharts enable row level security;
alter table public.code_projects enable row level security;
alter table public.attendance_courses enable row level security;
alter table public.assignments enable row level security;

-- AI quota RPC functions.
create or replace function public.consume_ai_request(p_user_id uuid, p_day date, p_limit integer)
returns table (allowed boolean, used integer)
language plpgsql
security definer
set search_path = public
as $$
declare
  v_count integer;
begin
  insert into public.ai_usage (user_id, day, count)
  values (p_user_id, p_day, 0)
  on conflict (user_id, day) do nothing;

  update public.ai_usage as u
     set count = u.count + 1
   where u.user_id = p_user_id
     and u.day = p_day
     and u.count < p_limit
  returning u.count into v_count;

  if v_count is not null then
    return query select true, v_count;
  else
    select u.count into v_count
      from public.ai_usage as u
     where u.user_id = p_user_id and u.day = p_day;
    return query select false, coalesce(v_count, p_limit);
  end if;
end;
$$;

create or replace function public.refund_ai_request(p_user_id uuid, p_day date)
returns void
language sql
security definer
set search_path = public
as $$
  update public.ai_usage
     set count = greatest(count - 1, 0)
   where user_id = p_user_id and day = p_day;
$$;

revoke all on function public.consume_ai_request(uuid, date, integer) from public;
revoke all on function public.refund_ai_request(uuid, date) from public;

do $$
begin
  if exists (select 1 from pg_roles where rolname = 'service_role') then
    execute 'grant execute on function public.consume_ai_request(uuid, date, integer) to service_role';
    execute 'grant execute on function public.refund_ai_request(uuid, date) to service_role';
  end if;
end
$$;
