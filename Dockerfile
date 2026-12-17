FROM node:24.15.0-slim@sha256:4e6b70dd6cbfc88c8157ba19aa3d9f9cce6ba4703576d55459e45efcbc9c5f5d AS frontend
WORKDIR /build
COPY developer_portal/package.json developer_portal/package-lock.json ./developer_portal/
RUN npm ci --prefix developer_portal
COPY developer_portal/ ./developer_portal/
COPY frictionmap_sdk/ ./frictionmap_sdk/
RUN VITE_API_BASE_URL=same-origin npm --prefix developer_portal run build \
    && npm --prefix frictionmap_sdk run build

FROM python:3.11.0-slim@sha256:b5ee5360b357dcd0ab2e1cc5e22fa589b6734bbd55776df6b1700994febf1527 AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 FRICTIONMAP_PRODUCT_HOST=0.0.0.0 SSL_CERT_FILE=/etc/ssl/certs/ca-certificates.crt
WORKDIR /app
# The pinned base has this Debian bundle but no default OpenSSL cert.pem.
# Both Python and libpq's sslrootcert=system must use the real system bundle.
RUN test -s /etc/ssl/certs/ca-certificates.crt \
    && python -c "import ssl; assert ssl.create_default_context().get_ca_certs()"
COPY deployment/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt \
    && rm /tmp/requirements.txt \
    && useradd --create-home --uid 10001 frictionmap \
    && mkdir /var/data && chown 10001:10001 /var/data
COPY product_backend/ ./product_backend/
COPY scripts/difficulty_interpretation.py scripts/research_common.py scripts/struggle_detection.py scripts/recommendation_engine.py ./scripts/
COPY scripts/feature_engineering/feature_extraction.py ./scripts/feature_engineering/
COPY demo_website/backend/__init__.py demo_website/backend/features.py demo_website/backend/contracts.py ./demo_website/backend/
COPY artifacts/regression_step11/initial_v1/model_manifest.json ./artifacts/regression_step11/initial_v1/model_manifest.json
COPY results/regression_step11/initial_v1/selection_lock.json ./results/regression_step11/initial_v1/selection_lock.json
COPY deployment/linear_pipeline.joblib ./artifacts/regression_step11/initial_v1/linear_pipeline.joblib
COPY deployment/MODEL_NOTICE.md ./deployment/MODEL_NOTICE.md
COPY --from=frontend /build/developer_portal/dist/ ./developer_portal/dist/
COPY --from=frontend /build/frictionmap_sdk/dist/ ./frictionmap_sdk/dist/
USER 10001:10001
EXPOSE 10000
CMD ["python", "-B", "-m", "product_backend.hosted_run"]
