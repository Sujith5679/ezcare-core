-- Consented synthetic conversation archive. Existing clinical capabilities are not restored.
do $$ begin if current_database()<>'ezcare_clinical_synthetic' then raise exception 'Isolated database required'; end if; end $$;
create role ezcare_history_owner nologin noinherit nobypassrls;
create role ezcare_history_runtime nologin noinherit nobypassrls;
create schema history_private authorization ezcare_history_owner;
revoke all on schema history_private from public;
set local role ezcare_history_owner;
alter default privileges in schema history_private revoke execute on functions from public;
create function history_private.ctx() returns jsonb language sql stable set search_path=pg_catalog as $$ select nullif(current_setting('ezcare.history_context',true),'')::jsonb $$;
create function history_private.actor() returns uuid language sql stable set search_path=pg_catalog as $$
 select case when c->>'role'='patient' and c->>'aal' in ('aal1','aal2') and (c->>'expires')::bigint>extract(epoch from clock_timestamp()) and (c->>'session')::uuid is not null then (c->>'actor')::uuid end from (select history_private.ctx() c)s;
$$;
create table history_private.preferences(owner uuid not null,profile uuid not null,enabled boolean not null default false,revision int not null default 0,primary key(owner,profile));
create table history_private.conversations(id uuid primary key,owner uuid not null,profile uuid not null,title text not null check(length(title) between 1 and 100),revision int not null,body jsonb not null check(jsonb_typeof(body)='array' and jsonb_array_length(body)<=32 and octet_length(body::text)<=80000),created_at timestamptz not null default now(),updated_at timestamptz not null default now(),expires_at timestamptz not null default now()+interval '30 days',foreign key(owner,profile) references history_private.preferences on delete cascade);
create index history_profile_recent on history_private.conversations(owner,profile,updated_at desc);
create table history_private.events(id bigint generated always as identity primary key,owner uuid not null,profile uuid not null,event text not null check(event in ('consent','revoke','save','rename','delete')),occurred_at timestamptz not null default now());
do $$ declare t text; begin foreach t in array array['preferences','conversations','events'] loop
 execute format('alter table history_private.%I enable row level security',t);
 execute format('alter table history_private.%I force row level security',t);
 execute format('create policy own on history_private.%I using(owner=history_private.actor() and profile=(history_private.ctx()->>''profile'')::uuid) with check(owner=history_private.actor() and profile=(history_private.ctx()->>''profile'')::uuid)',t);
 end loop; end $$;
grant usage on schema history_private to ezcare_history_runtime;
grant execute on all functions in schema history_private to ezcare_history_runtime;
grant select,insert,update,delete on all tables in schema history_private to ezcare_history_runtime;
grant usage on all sequences in schema history_private to ezcare_history_runtime;
create function history_private.dispatch(req jsonb) returns jsonb language plpgsql set search_path=pg_catalog as $$
declare a uuid:=history_private.actor(); p uuid:=(history_private.ctx()->>'profile')::uuid; op text:=req->>'action'; b jsonb:=req->'body'; pref history_private.preferences; c history_private.conversations; result jsonb;
begin
 if a is null or p is null then raise insufficient_privilege; end if;
 perform pg_advisory_xact_lock(hashtextextended(a::text||p::text,281));
 insert into history_private.preferences(owner,profile) values(a,p) on conflict do nothing;
 select * into pref from history_private.preferences where owner=a and profile=p for update;
 delete from history_private.conversations where owner=a and profile=p and expires_at<=now();
 if op='consent' then
  if (b->>'revision')::int<>pref.revision then raise serialization_failure; end if;
  update history_private.preferences set enabled=(b->>'enabled')::boolean,revision=revision+1 where owner=a and profile=p returning * into pref;
  if not pref.enabled then delete from history_private.conversations where owner=a and profile=p; end if;
  insert into history_private.events(owner,profile,event) values(a,p,case when pref.enabled then 'consent' else 'revoke' end);
 elsif op not in ('list','get') and not pref.enabled then raise insufficient_privilege;
 end if;
 if op='save' then
  if (b->>'epoch')::int<>pref.revision then raise serialization_failure; end if;
  select * into c from history_private.conversations where id=(b->>'id')::uuid for update;
  if c.id is null and (select count(*) from history_private.conversations where owner=a and profile=p)>=100 then raise check_violation; end if;
  insert into history_private.conversations(id,owner,profile,title,revision,body) values((b->>'id')::uuid,a,p,b->>'title',(b->>'revision')::int,b->'turns')
  on conflict(id) do update set revision=excluded.revision,body=excluded.body,updated_at=now()
   where history_private.conversations.owner=a and history_private.conversations.profile=p and history_private.conversations.revision<=excluded.revision;
  if not found then raise serialization_failure; end if;
  insert into history_private.events(owner,profile,event) values(a,p,'save');
 elsif op='rename' then
  update history_private.conversations set title=b->>'title',updated_at=now() where id=(b->>'id')::uuid and owner=a and profile=p;
  if not found then raise insufficient_privilege; end if;
  insert into history_private.events(owner,profile,event) values(a,p,'rename');
 elsif op='delete' then
  delete from history_private.conversations where id=(b->>'id')::uuid and owner=a and profile=p;
  insert into history_private.events(owner,profile,event) values(a,p,'delete');
 elsif op='get' then
  if not pref.enabled then raise insufficient_privilege; end if;
  select jsonb_build_object('id',id,'title',title,'turns',body,'created_at',created_at,'updated_at',updated_at) into result from history_private.conversations where id=(b->>'id')::uuid and owner=a and profile=p;
  if result is null then raise insufficient_privilege; end if;
  return result;
 elsif op not in ('list','consent','save','rename','delete') then raise check_violation;
 end if;
 return jsonb_build_object('enabled',pref.enabled,'revision',pref.revision,'retention_days',30,'conversations',coalesce((select jsonb_agg(v) from(select id,title,created_at,updated_at,revision from history_private.conversations where owner=a and profile=p and pref.enabled and (coalesce(b->>'query','')='' or title ilike '%'||replace(replace(replace(b->>'query','\','\\'),'%','\%'),'_','\_')||'%' or body::text ilike '%'||replace(replace(replace(b->>'query','\','\\'),'%','\%'),'_','\_')||'%') order by updated_at desc limit 100)v),'[]'::jsonb));
end $$;
grant execute on function history_private.dispatch(jsonb) to ezcare_history_runtime;
reset role;
