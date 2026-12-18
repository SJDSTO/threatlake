-- Merkt sich je OpenSearch-Index, bis wohin der Indexer schon übertragen hat
CREATE TABLE index_state (
    name       TEXT PRIMARY KEY,
    last_value TIMESTAMPTZ NOT NULL
);
GRANT SELECT ON index_state TO tl_read;
GRANT SELECT, INSERT, UPDATE, DELETE ON index_state TO tl_write;
