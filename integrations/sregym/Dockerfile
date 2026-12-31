# SREGym's own agent image, with FirstFault and its client added. setup.sh builds it.
FROM ghcr.io/sregym/agent-base:holmesgpt-0.50.0-8b54465e40cd@sha256:658ad5b8972d24044b25092e50a56c753ba055a9c6cc4952d8413430bbda3a21

COPY dist/ /tmp/dist/
# The image refuses packages that are younger than a week. These are pinned.
RUN python3.12 -m venv /opt/firstfault \
    && env -u PIP_UPLOADED_PRIOR_TO /opt/firstfault/bin/pip install --no-cache-dir \
        --requirement /tmp/dist/requirements.txt /tmp/dist/*.whl \
    && rm -r /tmp/dist

COPY integrations/sregym/clients/firstfault /opt/sregym/clients/firstfault
