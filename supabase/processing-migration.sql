-- Run once in Supabase SQL Editor to enable generated video clips.
create table if not exists public.generated_clips (
  id uuid primary key default gen_random_uuid(),
  project_id uuid not null references public.projects(id) on delete cascade,
  user_id uuid not null references auth.users(id) on delete cascade,
  title text not null default 'Generated clip',
  storage_path text not null,
  video_url text,
  duration_seconds integer not null default 0,
  created_at timestamptz not null default now()
);
create index if not exists generated_clips_user_project_idx on public.generated_clips(user_id, project_id);
alter table public.generated_clips enable row level security;
drop policy if exists "users read own generated clips" on public.generated_clips;
create policy "users read own generated clips" on public.generated_clips for select to authenticated using (auth.uid() = user_id);
insert into storage.buckets (id,name,public,file_size_limit,allowed_mime_types)
values ('generated-clips','generated-clips',false,209715200,array['video/mp4'])
on conflict (id) do update set public=false,file_size_limit=209715200;
drop policy if exists "users read own generated clip files" on storage.objects;
create policy "users read own generated clip files" on storage.objects for select to authenticated
using (bucket_id='generated-clips' and (storage.foldername(name))[1]=auth.uid()::text);