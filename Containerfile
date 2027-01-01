FROM registry.access.redhat.com/ubi9/python-311

USER 0

# Install oc + helm + kubeseal CLI tools (git is already in the base image)
RUN curl -sL https://mirror.openshift.com/pub/openshift-v4/x86_64/clients/ocp/stable/openshift-client-linux.tar.gz \
    | tar xzf - -C /usr/local/bin oc kubectl && \
    curl -sL https://get.helm.sh/helm-v3.17.3-linux-amd64.tar.gz \
    | tar xzf - --strip-components=1 -C /usr/local/bin linux-amd64/helm && \
    curl -sL https://github.com/bitnami-labs/sealed-secrets/releases/download/v0.27.3/kubeseal-0.27.3-linux-amd64.tar.gz \
    | tar xzf - -C /usr/local/bin kubeseal && \
    chmod +x /usr/local/bin/oc /usr/local/bin/kubectl /usr/local/bin/helm /usr/local/bin/kubeseal

WORKDIR /opt/app-root/src
COPY . .
RUN pip install --no-cache-dir . && \
    # OpenShift runs the pod with a random UID in group 0: no root-owned leftovers in HOME
    # (e.g. .cache from an emulated build), and HOME writable for helm/git caches.
    rm -rf /opt/app-root/src/.cache && \
    chgrp -R 0 /opt/app-root/src && chmod -R g+rwX /opt/app-root/src

EXPOSE 8080

USER 1001

CMD ["uvicorn", "lab_runner.web:app", "--host", "0.0.0.0", "--port", "8080"]
