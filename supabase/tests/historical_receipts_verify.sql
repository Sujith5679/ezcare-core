do $test$
begin
    assert (
        select count(*) = 2 and array_agg(receipt.revision order by event.id) = array[1, 2]::bigint[]
            and bool_and(receipt.operation_id = event.operation_id and receipt.action = event.action
                and receipt.notice_version = event.notice_version and receipt.occurred_at = event.occurred_at
                and receipt.outcome = 'transitioned')
        from app_private.consent_operation_receipts as receipt
        join app_private.consent_events as event on event.id = receipt.consent_event_id
            and event.scope = receipt.scope and event.patient_id = receipt.patient_id
        where receipt.patient_id = '00000000-0000-4000-9000-000000000010'
    ), 'receipt backfill preserves both historical transitions and their operation IDs';
end;
$test$;
\echo 'Populated consent receipt upgrade passed'
