CREATE TABLE ai_security_events (
    id BIGINT GENERATED ALWAYS AS IDENTITY
        PRIMARY KEY,

    request_id UUID NOT NULL,
    user_id TEXT NOT NULL,

    operation TEXT NOT NULL,
    decision TEXT NOT NULL,

    reason_code TEXT NOT NULL,
    policy_version TEXT NOT NULL,

    pii_types TEXT[] NOT NULL DEFAULT '{}',

    created_at TIMESTAMPTZ NOT NULL
        DEFAULT NOW()
);

INSERT INTO ai_security_events (
    request_id,
    user_id,
    operation,
    decision,
    reason_code,
    policy_version
)
VALUES (
    '00000000-0000-0000-0000-000000000001',
    'employee-001',
    'get_case_details',
    'DENY',
    'RESOURCE_ACCESS_DENIED',
    'v1'
);

SELECT
    user_id,
    reason_code,
    COUNT(*) AS incidents
FROM ai_security_events
WHERE
    decision = 'DENY'
    AND created_at >= NOW() - INTERVAL '1 day'
GROUP BY
    user_id,
    reason_code
ORDER BY
    incidents DESC;
