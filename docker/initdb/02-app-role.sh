if [ -n "${APP_DB_PASSWORD:-}" ]; then
  for target_db in "${POSTGRES_DB:-aidj}" aidj_test; do
    psql -v ON_ERROR_STOP=1 \
      -v app_password="$APP_DB_PASSWORD" \
      -v owner="${POSTGRES_USER:-aidj}" \
      -v target_db="$target_db" \
      --username "${POSTGRES_USER:-aidj}" --dbname "$target_db" <<'SQL'
SELECT format('CREATE ROLE aidj_app LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD %L', :'app_password')
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'aidj_app') \gexec
SELECT format('ALTER ROLE aidj_app PASSWORD %L', :'app_password') \gexec
GRANT CONNECT ON DATABASE :"target_db" TO aidj_app;
GRANT USAGE ON SCHEMA public TO aidj_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO aidj_app;
GRANT USAGE, SELECT, UPDATE ON ALL SEQUENCES IN SCHEMA public TO aidj_app;
ALTER DEFAULT PRIVILEGES FOR ROLE :"owner" IN SCHEMA public
  GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO aidj_app;
ALTER DEFAULT PRIVILEGES FOR ROLE :"owner" IN SCHEMA public
  GRANT USAGE, SELECT, UPDATE ON SEQUENCES TO aidj_app;
SQL
  done
else
  echo "APP_DB_PASSWORD is not set: the application database role was not created"
fi
