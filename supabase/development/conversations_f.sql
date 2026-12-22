-- Explicit optional autosave; original owner/profile/epoch RLS remains authoritative.
do $$ begin if current_database()<>'ezcare_clinical_synthetic' then raise exception 'Isolated database required'; end if; end $$;
set local role ezcare_history_owner;
alter table history_private.preferences add column automatic boolean not null default false;
alter table history_private.preferences add constraint automatic_requires_consent check(not automatic or enabled);
alter table history_private.events drop constraint events_event_check;
alter table history_private.events add constraint events_event_check check(event in('consent','revoke','save','rename','delete','autosave_enabled','autosave_disabled'));
create table history_private.deleted_conversations(owner uuid not null,profile uuid not null,id uuid not null,deleted_at timestamptz not null default now(),primary key(owner,profile,id),foreign key(owner,profile) references history_private.preferences on delete cascade);
alter table history_private.deleted_conversations enable row level security;
alter table history_private.deleted_conversations force row level security;
create policy own on history_private.deleted_conversations using(owner=history_private.actor() and profile=(history_private.ctx()->>'profile')::uuid) with check(owner=history_private.actor() and profile=(history_private.ctx()->>'profile')::uuid);
grant select,insert,delete on history_private.deleted_conversations to ezcare_history_runtime;
alter function history_private.dispatch(jsonb) rename to dispatch_e;
create function history_private.dispatch(req jsonb) returns jsonb language plpgsql set search_path=pg_catalog as $$
declare a uuid:=history_private.actor(); p uuid:=(history_private.ctx()->>'profile')::uuid;
 op text:=req->>'action'; b jsonb:=req->'body'; result jsonb; pref history_private.preferences;
begin
 -- Establish the original live identity, role, row lock and consent boundary.
 result:=history_private.dispatch_e(jsonb_build_object('action','list','body','{}'::jsonb));
 select * into pref from history_private.preferences where owner=a and profile=p for update;
 delete from history_private.deleted_conversations where owner=a and profile=p and deleted_at<now()-interval '30 days';
 if op='automatic' then
  if not pref.enabled or (b->>'revision')::int is distinct from pref.revision or b->>'confirmed' is distinct from 'true' or jsonb_typeof(b->'enabled') is distinct from 'boolean' then raise serialization_failure; end if;
  update history_private.preferences set automatic=(b->>'enabled')::boolean,revision=revision+1 where owner=a and profile=p;
  insert into history_private.events(owner,profile,event) values(a,p,case when (b->>'enabled')::boolean then 'autosave_enabled' else 'autosave_disabled' end);
  result:=history_private.dispatch_e(jsonb_build_object('action','list','body','{}'::jsonb));
 else
  if op='save' and b->>'automatic'='true' and not pref.automatic then raise insufficient_privilege; end if;
  if op='save' and b->>'automatic'='true' and exists(select 1 from history_private.deleted_conversations where owner=a and profile=p and id=(b->>'id')::uuid) then raise insufficient_privilege; end if;
  if op='delete' then insert into history_private.deleted_conversations(owner,profile,id) values(a,p,(b->>'id')::uuid) on conflict do nothing; end if;
  if op='consent' and b->>'enabled'='false' then update history_private.preferences set automatic=false where owner=a and profile=p; end if;
  result:=history_private.dispatch_e(req);
 end if;
 if op<>'get' then
  select * into pref from history_private.preferences where owner=a and profile=p;
  result:=result||jsonb_build_object('automatic',pref.automatic);
 end if;
 return result;
end $$;
grant execute on function history_private.dispatch(jsonb) to ezcare_history_runtime;
reset role;
