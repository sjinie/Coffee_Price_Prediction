#!/usr/bin/env bash
# PostgreSQL 볼륨을 처음 만들 때 컨테이너가 한 번 실행한다(compose.yaml).
# 파이프라인은 표를 만들고 쓰는 계정, API는 읽기만 하는 계정을 쓴다. 표는 배포할 때 만든다(coffee/schema.sql).
set -euo pipefail
psql -U postgres -d "$POSTGRES_DB" -v ON_ERROR_STOP=1 <<'SQL'
\getenv db POSTGRES_DB
\getenv pipeline_password COFFEE_PIPELINE_DB_PASSWORD
\getenv api_password COFFEE_API_DB_PASSWORD
CREATE ROLE coffee_pipeline LOGIN PASSWORD :'pipeline_password';
CREATE ROLE coffee_api LOGIN PASSWORD :'api_password';
REVOKE ALL ON DATABASE :"db" FROM PUBLIC;
GRANT CONNECT ON DATABASE :"db" TO coffee_pipeline, coffee_api;
GRANT CREATE, USAGE ON SCHEMA public TO coffee_pipeline;
GRANT USAGE ON SCHEMA public TO coffee_api;
ALTER DEFAULT PRIVILEGES FOR ROLE coffee_pipeline IN SCHEMA public GRANT SELECT ON TABLES TO coffee_api;
SQL
