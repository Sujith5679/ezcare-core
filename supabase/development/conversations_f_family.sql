-- Parent withdrawal governs archives too; regrant never restores prior consent.
do $$ begin if current_database()<>'ezcare_clinical_synthetic' then raise exception 'Isolated database required'; end if; end $$;
set local role ezcare_family_owner;
create function family_private.history_profile_open(a uuid,pid uuid) returns boolean language sql stable security definer set search_path=pg_catalog as $$
 select not exists(select 1 from family_private.profiles where id=pid) or exists(select 1 from family_private.profiles where id=pid and owner=a and consented);
$$;
grant usage on schema family_private to ezcare_history_runtime,ezcare_history_owner;
grant execute on function family_private.history_profile_open(uuid,uuid),family_private.actor(),family_private.ctx() to ezcare_history_runtime,ezcare_history_owner;
reset role;
set local role ezcare_history_owner;
do $$ declare t text; begin foreach t in array array['preferences','conversations','events','deleted_conversations'] loop
 execute format('create policy current_parent on history_private.%I as restrictive to ezcare_history_runtime using(family_private.history_profile_open(owner,profile)) with check(family_private.history_profile_open(owner,profile))',t);
end loop; end $$;
grant usage on schema history_private to ezcare_family_owner;
grant select(owner,profile,enabled,automatic,revision),update(enabled,automatic,revision) on history_private.preferences to ezcare_family_owner;
grant select(owner,profile),delete on history_private.conversations to ezcare_family_owner;
grant insert on history_private.events to ezcare_family_owner;
grant usage on all sequences in schema history_private to ezcare_family_owner;
create policy parent_archive_preference_select on history_private.preferences for select to ezcare_family_owner using(owner=family_private.actor() and profile=(family_private.ctx()->>'profile')::uuid);
create policy parent_archive_preference_update on history_private.preferences for update to ezcare_family_owner using(owner=family_private.actor() and profile=(family_private.ctx()->>'profile')::uuid) with check(owner=family_private.actor() and profile=(family_private.ctx()->>'profile')::uuid and not enabled and not automatic);
create policy parent_archive_delete_scope on history_private.conversations for select to ezcare_family_owner using(owner=family_private.actor() and profile=(family_private.ctx()->>'profile')::uuid);
create policy parent_archive_delete on history_private.conversations for delete to ezcare_family_owner using(owner=family_private.actor() and profile=(family_private.ctx()->>'profile')::uuid);
create policy parent_archive_event on history_private.events for insert to ezcare_family_owner with check(owner=family_private.actor() and profile=(family_private.ctx()->>'profile')::uuid and event='revoke');
reset role;
set local role ezcare_family_owner;
create function family_private.revoke_archive_consent() returns trigger language plpgsql security definer set search_path=pg_catalog as $$
begin
 if old.consented and not new.consented then
  update history_private.preferences set enabled=false,automatic=false,revision=revision+1 where owner=new.owner and profile=new.id;
  delete from history_private.conversations where owner=new.owner and profile=new.id;
  insert into history_private.events(owner,profile,event) values(new.owner,new.id,'revoke');
 end if;
 return new;
end $$;
create trigger revoke_child_archive after update of consented on family_private.profiles for each row execute function family_private.revoke_archive_consent();
reset role;
