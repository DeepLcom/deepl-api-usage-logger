CREATE TABLE IF NOT EXISTS translation_usage (
    logged_at         TIMESTAMPTZ NOT NULL,
    logged_date       DATE NOT NULL,
    source_lang       VARCHAR(10),
    target_lang       VARCHAR(10),
    billed_characters INTEGER,
    api_key_alias        VARCHAR(255),
    request_id        VARCHAR(255),
    reporting_tag     VARCHAR(100),
    is_success        BOOLEAN NOT NULL DEFAULT true,
    error_code        VARCHAR(100),
    error_http_status INTEGER,
    error_message     VARCHAR(1000),
    translation_type  VARCHAR(10) NOT NULL DEFAULT 'Text',
    document_type     VARCHAR(10)
);
