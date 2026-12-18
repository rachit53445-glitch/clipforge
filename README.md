# ClipForge AI

ClipForge AI is an early-access creator workspace built with Next.js, Supabase, Groq Whisper and an FFmpeg worker.

## Current features in this repository
- Landing page and email/password authentication
- Protected creator dashboard
- Private source video upload (100 MB cap)
- Processing handoff from the app to a separate worker
- Worker transcription with Groq Whisper, highlight selection with Groq Llama, portrait MP4 rendering with FFmpeg
- Generated clip storage and dashboard preview/download

## Required setup before processing works
1. Configure `NEXT_PUBLIC_SUPABASE_URL` and `NEXT_PUBLIC_SUPABASE_ANON_KEY` in Vercel.
2. Run `supabase/processing-migration.sql` in the existing Supabase project's SQL Editor.
3. Deploy the `worker` directory using its Dockerfile on a worker host such as Render.
4. Configure worker secrets: `GROQ_API_KEY`, `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, and `CLIPFORGE_WORKER_SECRET`.
5. Configure `CLIPFORGE_WORKER_URL` and the same `CLIPFORGE_WORKER_SECRET` in Vercel, then redeploy.

Never commit API keys or Supabase service-role keys. Do not put secrets in variables prefixed with `NEXT_PUBLIC_`.

## Known MVP limitations
- Highlight discovery currently depends on spoken audio.
- The worker center-crops to 9:16; smart face tracking, styled captions and a full timeline editor are not implemented.
- Worker background tasks are in-process and not a durable queue; use a persistent worker and add queue/retry/quotas before public paid launch.
- Signed clip links expire after seven days.
- Pricing shown in the app is provisional and does not imply unlimited processing.
