# Tahakom MLOps course v6.5
# Airflow 3 standalone image with the course package and CPU dependencies.
# Built from the repo root by docker-compose.yaml in this folder.
FROM apache/airflow:3.1.0-python3.12
USER airflow
COPY requirements/base.txt /tmp/base.txt
RUN pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu torch \
 && pip install --no-cache-dir -r /tmp/base.txt
COPY --chown=airflow pyproject.toml /opt/course/pyproject.toml
COPY --chown=airflow src /opt/course/src
RUN pip install --no-cache-dir /opt/course
# The work volume is mounted here: create it as airflow, or Docker creates it owned by root and every task
# fails with "Permission denied: '/opt/airflow/work/validate'".
RUN mkdir -p /opt/airflow/work
