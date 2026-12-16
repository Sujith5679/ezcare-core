-- Add an explicit, enforceable link from each fact to its original consent event.
-- Applied transactionally only in the isolated development database; base history is retained.
do $$ begin
 if current_database()<>'ezcare_clinical_synthetic' then raise exception 'Isolated database required'; end if;
end $$;
alter table memory_private.consents add column consent_epoch integer;
with ordered as (
 select profile_id, revision, row_number() over(partition by profile_id order by revision)::integer epoch
 from memory_private.consents
)
update memory_private.consents c set consent_epoch=o.epoch from ordered o
where (c.profile_id,c.revision)=(o.profile_id,o.revision);
alter table memory_private.consents alter column consent_epoch set not null;
alter table memory_private.consents add unique(profile_id,consent_epoch);
alter table memory_private.facts add foreign key(profile_id,consent_epoch)
 references memory_private.consents(profile_id,consent_epoch) on delete cascade;
create function memory_private.bind_consent_epoch() returns trigger language plpgsql
security invoker set search_path=pg_catalog,memory_private as $$
begin
 select consent_epoch into new.consent_epoch from memory_private.profiles where id=new.profile_id;
 return new;
end $$;
alter function memory_private.bind_consent_epoch() owner to ezcare_memory_owner;
revoke all on function memory_private.bind_consent_epoch() from public;
grant execute on function memory_private.bind_consent_epoch() to ezcare_memory_runtime;
create trigger consent_epoch_binding before insert on memory_private.consents
for each row execute function memory_private.bind_consent_epoch();
alter policy own_consents on memory_private.consents
 using(owner=memory_private.actor() and profile_id=memory_private.active() and exists(
 select 1 from memory_private.profiles p where p.id=profile_id))
 with check(owner=memory_private.actor() and profile_id=memory_private.active() and exists(
 select 1 from memory_private.profiles p where p.id=profile_id));
