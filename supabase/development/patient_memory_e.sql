-- Own synthetic facts only. Existing staff scenario permissions remain unchanged.
do $$ begin if current_database()<>'ezcare_clinical_synthetic' then raise exception 'Isolated database required'; end if; end $$;
set local role ezcare_family_owner;
grant usage on schema family_private to ezcare_memory_runtime,ezcare_memory_owner;
grant references(id) on family_private.profiles to ezcare_memory_owner;
grant execute on function family_private.allowed(uuid,text) to ezcare_memory_runtime,ezcare_memory_owner;
create function family_private.lock_memory_scope() returns void language plpgsql security definer set search_path=pg_catalog as $$
declare p family_private.profiles;
begin
 if family_private.ctx()->>'role'<>'patient' then raise insufficient_privilege; end if;
 select * into p from family_private.profiles where id=(family_private.ctx()->>'profile')::uuid and owner=family_private.actor() for share;
 if p.id is null or not family_private.allowed(p.id,'records.read') then raise insufficient_privilege; end if;
 if p.revision<>(family_private.ctx()->>'family_revision')::int then raise serialization_failure; end if;
end $$;
grant execute on function family_private.lock_memory_scope() to ezcare_memory_runtime;
reset role;
set local role ezcare_memory_owner;
create function memory_private.family_scope() returns uuid language sql stable set search_path=pg_catalog as $$ select (nullif(current_setting('ezcare.memory_context',true),'')::jsonb->>'family_profile')::uuid $$;
grant execute on function memory_private.family_scope() to ezcare_memory_runtime;
alter table memory_private.profiles add column family_profile uuid default memory_private.family_scope() references family_private.profiles on delete cascade;
alter table memory_private.operations add column family_profile uuid default memory_private.family_scope() references family_private.profiles on delete cascade;
create index memory_family_profiles on memory_private.profiles(owner,family_profile);
create or replace function memory_private.actor() returns uuid language sql stable set search_path=pg_catalog as $$
 select case when (c->>'expires')::bigint>extract(epoch from clock_timestamp()) and (c->>'session')::uuid is not null and (
  (c->>'role' in ('doctor','admin') and c->>'aal'='aal2') or
  (c->>'role'='patient' and c->>'aal' in ('aal1','aal2') and memory_private.family_scope() is not null and family_private.allowed(memory_private.family_scope(),'records.read'))
 ) then (c->>'actor')::uuid end from(select nullif(current_setting('ezcare.memory_context',true),'')::jsonb c)s;
$$;
create policy family_profiles on memory_private.profiles as restrictive to ezcare_memory_runtime using((current_setting('ezcare.memory_context')::jsonb->>'role')<>'patient' or family_profile=memory_private.family_scope()) with check((current_setting('ezcare.memory_context')::jsonb->>'role')<>'patient' or family_profile=memory_private.family_scope());
create policy family_operations on memory_private.operations as restrictive to ezcare_memory_runtime using((current_setting('ezcare.memory_context')::jsonb->>'role')<>'patient' or family_profile=memory_private.family_scope()) with check((current_setting('ezcare.memory_context')::jsonb->>'role')<>'patient' or family_profile=memory_private.family_scope());
create policy family_consents on memory_private.consents as restrictive to ezcare_memory_runtime using((current_setting('ezcare.memory_context')::jsonb->>'role')<>'patient' or exists(select 1 from memory_private.profiles p where p.id=profile_id and p.family_profile=memory_private.family_scope())) with check((current_setting('ezcare.memory_context')::jsonb->>'role')<>'patient' or exists(select 1 from memory_private.profiles p where p.id=profile_id and p.family_profile=memory_private.family_scope()));
grant select(id,owner,family_profile,consent,revision,consent_epoch),update(consent,revision,consent_epoch) on memory_private.profiles to ezcare_family_owner;
grant insert on memory_private.consents to ezcare_family_owner;
create policy parent_revoke_read on memory_private.profiles for select to ezcare_family_owner using(owner=family_private.actor() and family_profile=(family_private.ctx()->>'profile')::uuid);
create policy parent_revoke_update on memory_private.profiles for update to ezcare_family_owner using(owner=family_private.actor() and family_profile=(family_private.ctx()->>'profile')::uuid) with check(owner=family_private.actor() and family_profile=(family_private.ctx()->>'profile')::uuid and not consent);
create policy parent_revoke_event on memory_private.consents for insert to ezcare_family_owner with check(owner=family_private.actor() and action='revoke' and exists(select 1 from memory_private.profiles p where p.id=profile_id and p.family_profile=(family_private.ctx()->>'profile')::uuid));
reset role;
set local role ezcare_family_owner;
grant usage on schema memory_private to ezcare_family_owner;
create function family_private.revoke_memory_consent() returns trigger language plpgsql security definer set search_path=pg_catalog as $$
declare p record;
begin
 if old.consented and not new.consented then
  for p in update memory_private.profiles set consent=false,revision=revision+1,consent_epoch=consent_epoch+1 where owner=new.owner and family_profile=new.id and consent returning id,owner,revision loop
   insert into memory_private.consents(profile_id,owner,revision,action,scope,notice_version,session_id) values(p.id,p.owner,p.revision,'revoke','synthetic_record_storage_and_access','synthetic-clinical-memory-v1',(family_private.ctx()->>'session')::uuid);
  end loop;
 end if;
 return new;
end $$;
create trigger revoke_child_memory after update of consented on family_private.profiles for each row execute function family_private.revoke_memory_consent();
reset role;
