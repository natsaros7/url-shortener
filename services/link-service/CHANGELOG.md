# Changelog

## [1.0.1](https://github.com/natsaros7/url-shortener/compare/link-service-v1.0.0...link-service-v1.0.1) (2026-12-03)


### Bug Fixes

* **link-service:** build the jar natively for every image platform ([2644425](https://github.com/natsaros7/url-shortener/commit/2644425d18a374ea6a87b325a244618e3b3b06a4))

## 1.0.0 (2026-12-03)


### Features

* **link-service:** add create and resolve use cases with collision retry ([0b40bd4](https://github.com/natsaros7/url-shortener/commit/0b40bd48be5b8a48fba3b72b1de9a88d70c30748))
* **link-service:** add link domain with base62 codes and url rules ([7d6fc62](https://github.com/natsaros7/url-shortener/commit/7d6fc6250de321419eaf105fe635bc62a237b06c))
* **link-service:** expose create and redirect endpoints with problem details ([74be18e](https://github.com/natsaros7/url-shortener/commit/74be18e7faca666dfea4886b73dbf5880f656a28))
* **link-service:** persist links with jdbc and on-conflict insert ([0bf8633](https://github.com/natsaros7/url-shortener/commit/0bf8633d1ac2bb54ec01eb44cb21bc5009ab7726))
* **releases:** add link-service image, nginx edge, compose stack and smoke test ([638900f](https://github.com/natsaros7/url-shortener/commit/638900f7de77a663c64862cd7ed9745428196f60))
* **releases:** add observability profile with prometheus and grafana dashboards ([2344abf](https://github.com/natsaros7/url-shortener/commit/2344abffdb7a4ee856c4b6cada0ba0e52e765bea))


### Bug Fixes

* **link-service:** bound target URL encoded length and expiry ([b90dc65](https://github.com/natsaros7/url-shortener/commit/b90dc65a70c662799919b233b8c81257fecdef71))
* **link-service:** harden alias bounds and own-host check ([32c081a](https://github.com/natsaros7/url-shortener/commit/32c081afae8dd74604bd25f40d3f3fc121eeb4a6))
* **releases:** assert metrics tag, tidy panels, persist prometheus data ([a28c3ca](https://github.com/natsaros7/url-shortener/commit/a28c3ca19b0c368cdaa11330d16f258505337849))
