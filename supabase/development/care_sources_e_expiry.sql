-- Bounded expiry erasure, with no ability to read or deliver a source packet.
do $$ begin if current_database()<>'ezcare_clinical_synthetic' then raise exception 'Isolated database required'; end if; end $$;
create role ezcare_source_expiry nologin noinherit nobypassrls;
grant usage,create on schema source_private to ezcare_source_expiry;
grant select(id,expires_at,active,revision,snapshot,draft),update(active,revision,snapshot,draft) on source_private.packets to ezcare_source_expiry;
create policy expired_packets on source_private.packets to ezcare_source_expiry
 using(expires_at<=extract(epoch from clock_timestamp()))
 with check(expires_at<=extract(epoch from clock_timestamp()) and not active and snapshot='{}'::jsonb and draft is null);
set local role ezcare_source_expiry;
create function source_private.expire(p jsonb) returns jsonb language plpgsql security definer set search_path=pg_catalog as $$
declare n int;
begin
 if p->>'action'<>'expire' then raise insufficient_privilege; end if;
 with batch as(select id from source_private.packets where active and expires_at<=extract(epoch from clock_timestamp()) order by expires_at limit 16 for update skip locked)
 update source_private.packets set active=false,snapshot='{}',draft=null,revision=revision+1 where id in(select id from batch);
 get diagnostics n=row_count;
 return jsonb_build_object('expired',n);
end $$;
revoke all on function source_private.expire(jsonb) from public;
reset role;
revoke create on schema source_private from ezcare_source_expiry;
grant execute on function source_private.expire(jsonb) to ezcare_source_runtime;
