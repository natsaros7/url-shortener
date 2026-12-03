# Build context is the repo root (`docker build -f services/link-service/Dockerfile .`).
# The jar is the same on every CPU, so the build stage runs natively and only the runtime stage is per platform.
FROM --platform=$BUILDPLATFORM eclipse-temurin:25-jdk AS build
WORKDIR /workspace
COPY .mvn/ .mvn/
COPY mvnw pom.xml ./
COPY services/link-service/pom.xml services/link-service/pom.xml
RUN ./mvnw -B -ntp -q -pl services/link-service -am dependency:go-offline
COPY services/link-service/src services/link-service/src
RUN ./mvnw -B -ntp -q -pl services/link-service -am -DskipTests package
RUN java -Djarmode=tools -jar services/link-service/target/link-service-*.jar extract --layers --launcher \
    --destination /workspace/extracted

# eclipse-temurin images are Ubuntu-based and already have a non-root "ubuntu" user at uid 1000,
# so a fresh --uid 1000 useradd would clash.
FROM eclipse-temurin:25-jre AS runtime
RUN useradd --system --no-create-home --shell /usr/sbin/nologin app
WORKDIR /app
COPY --from=build --chown=app:app /workspace/extracted/dependencies/ ./
COPY --from=build --chown=app:app /workspace/extracted/spring-boot-loader/ ./
COPY --from=build --chown=app:app /workspace/extracted/snapshot-dependencies/ ./
COPY --from=build --chown=app:app /workspace/extracted/application/ ./
USER app
EXPOSE 8080
ENTRYPOINT ["java", "org.springframework.boot.loader.launch.JarLauncher"]
