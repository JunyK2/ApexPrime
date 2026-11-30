-- ApexPrime migration 012: candle-by-candle replay, theme preference and Gemini retry fallback.
-- Safe to re-run. Trading remains paper-only.

alter table public.apex_settings
  add column if not exists theme_mode text not null default 'system',
  add column if not exists openrouter_fallback_enabled boolean not null default true;

alter table public.apex_settings
  drop constraint if exists apex_settings_theme_mode_check;
alter table public.apex_settings
  add constraint apex_settings_theme_mode_check
  check (theme_mode in ('system','light','dark'));

comment on column public.apex_settings.theme_mode is
  'PWA appearance preference: system follows Android/browser color scheme; light and dark force a theme.';
comment on column public.apex_settings.openrouter_fallback_enabled is
  'When false, Gemini transient/high-demand errors are retried up to 15 times at 2-minute intervals; OpenRouter is not used as automatic fallback.';

create table if not exists public.trade_replay_candles (
  trade_id uuid not null references public.trades(id) on delete cascade,
  open_time timestamptz not null,
  close_time timestamptz not null,
  open numeric(20,8) not null check (open > 0),
  high numeric(20,8) not null check (high > 0),
  low numeric(20,8) not null check (low > 0),
  close numeric(20,8) not null check (close > 0),
  volume numeric(28,8) not null default 0 check (volume >= 0),
  created_at timestamptz not null default now(),
  primary key (trade_id, open_time),
  check (high >= low),
  check (high >= open and high >= close),
  check (low <= open and low <= close),
  check (close_time >= open_time)
);

create index if not exists trade_replay_candles_trade_time_idx
  on public.trade_replay_candles (trade_id, open_time asc);

alter table public.trade_replay_candles enable row level security;
do $$
begin
  if not exists (
    select 1 from pg_policies
    where schemaname='public' and tablename='trade_replay_candles'
      and policyname='trade_replay_candles_admin_read'
  ) then
    create policy trade_replay_candles_admin_read
      on public.trade_replay_candles for select to authenticated
      using (public.is_apex_admin());
  end if;
end $$;

grant select on public.trade_replay_candles to authenticated;
grant all on public.trade_replay_candles to service_role;

alter table public.run_requests drop constraint if exists run_requests_request_type_check;
alter table public.run_requests add constraint run_requests_request_type_check check (request_type in (
  'force_analysis','close_open_trade','close_trade','cancel_pending_entry','run_tests',
  'manual_external_analysis','export_text','export_chart_images','add_virtual_balance','groq_report',
  'build_trade_replay'
));

