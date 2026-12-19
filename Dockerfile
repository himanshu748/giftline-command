# Giftline Command live demo image (InterSystems Developer Cloud or any container host).
# One container: SCO Community Edition with Giftline installed at start-up, control tower on port 8080.
# The local edition still uses docker-compose.yml and install.py.
FROM containers.intersystems.com/intersystems/supplychainorchestrator-community:2026.1-1.7.3

USER root
COPY --chown=irisowner:irisowner . /app
RUN mkdir -p /app/devcloud/bin \
 && cp /app/devcloud/docker-shim.py /app/devcloud/bin/docker \
 && chmod +x /app/devcloud/bin/docker /app/devcloud/start.sh \
 && chown -R irisowner:irisowner /app

USER irisowner
# Size IRIS for a small container (about 1 GB): fixed 256 MB global buffers instead of 25% of the host.
RUN iris start IRIS quietly \
 && iris merge IRIS /app/devcloud/memory.cpf \
 && iris stop IRIS quietly

ENV PORT=8080
EXPOSE 8080
ENTRYPOINT ["/tini", "--", "/app/devcloud/start.sh"]
