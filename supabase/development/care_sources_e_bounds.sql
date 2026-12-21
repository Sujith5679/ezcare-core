-- Bound metadata work before aggregation; preserve the installed dispatch history.
do $$ begin if current_database()<>'ezcare_clinical_synthetic' then raise exception 'Isolated database required'; end if; end $$;
set local role ezcare_source_owner;
do $$ declare d text; old text:='from source_private.packets),''[]''));'; begin
 select pg_get_functiondef('source_private.base_dispatch_e1(jsonb)'::regprocedure) into d;
 if strpos(d,old)=0 then raise exception 'Unexpected source list version'; end if;
 d:=replace(d,'source_private.fresh(packets)','source_private.fresh(packets::source_private.packets)');
 d:=replace(d,old,'from(select * from source_private.packets order by active desc,recorded_at desc limit 16) packets),''[]''));');
 execute d;
end $$;
reset role;
