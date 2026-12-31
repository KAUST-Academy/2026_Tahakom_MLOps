# Tahakom MLOps course v6.4
# Course tools image (CPU): the repo plus requirements/base.txt. Labs reference it
# as COURSE_IMAGE and always by digest:
#   docker build -t $REG/mlops-labs:dev . && docker push $REG/mlops-labs:dev
#   export COURSE_IMAGE=$(docker buildx imagetools inspect $REG/mlops-labs:dev --format '{{json .Manifest}}' \
#       | jq -r '"'$REG'/mlops-labs@" + .digest')
FROM python:3.12-slim
ENV PIP_NO_CACHE_DIR=1 PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 MLFLOW_DISABLE_AGENT_HINT=1
WORKDIR /course
COPY requirements/base.txt requirements/base.txt
RUN pip install --index-url https://download.pytorch.org/whl/cpu torch \
 && pip install -r requirements/base.txt
COPY . .
RUN pip install -e . && python scripts/make_fixtures.py \
 && useradd --uid 10001 --create-home course && chown -R 10001 /course
USER 10001
