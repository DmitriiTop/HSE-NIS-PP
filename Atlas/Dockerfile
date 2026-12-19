FROM golang:1.25-alpine AS build
WORKDIR /src
COPY . .
RUN CGO_ENABLED=0 go build -trimpath -o /atlas .

FROM alpine:3.22
RUN mkdir /data && chown 10001:10001 /data
COPY --from=build /atlas /atlas
USER 10001:10001
ENV DATA=/data ADDR=0.0.0.0:8080
ENTRYPOINT ["/atlas"]
