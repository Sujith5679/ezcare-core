create extension if not exists vector with schema extensions version '0.8.2';

do $migration$
begin
    if not exists (
        select 1
        from pg_catalog.pg_extension as extension
        join pg_catalog.pg_namespace as namespace on namespace.oid = extension.extnamespace
        where extension.extname = 'vector'
          and extension.extversion = '0.8.2'
          and namespace.nspname = 'extensions'
    ) then
        raise exception 'EzCare requires vector 0.8.2 in the extensions schema';
    end if;
end;
$migration$;
