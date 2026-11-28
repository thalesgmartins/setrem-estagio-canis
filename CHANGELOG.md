# Changelog

## [0.4.2](https://github.com/thalesgmartins/setrem-estagio-canis/compare/v0.4.1...v0.4.2) (2026-11-28)


### Bug Fixes

* **security:** harden cookies, avatar uploads, backup atomicity, and cropper Esc ([ced60ca](https://github.com/thalesgmartins/setrem-estagio-canis/commit/ced60ca054aae3fb6c753f82f2ea9b02db753b1a))

## [0.4.1](https://github.com/thalesgmartins/setrem-estagio-canis/compare/v0.4.0...v0.4.1) (2026-11-28)


### Bug Fixes

* **backup:** upgrade docker base to debian trixie for pg_dump 17 and log stderr ([069d95f](https://github.com/thalesgmartins/setrem-estagio-canis/commit/069d95f5e348053720c91bb403a092812def2ae1))

## [0.4.0](https://github.com/thalesgmartins/setrem-estagio-canis/compare/v0.3.1...v0.4.0) (2026-11-28)


### Features

* **admin:** add backup trigger and download panel in admin settings ([1b18b0b](https://github.com/thalesgmartins/setrem-estagio-canis/commit/1b18b0be212b52c17245c8aaac6d8745a1f9e2e2))
* **backup:** add automated database and media backup engine with rclone support ([c841e41](https://github.com/thalesgmartins/setrem-estagio-canis/commit/c841e411c594e6e50b4528f23f59d64587d42639))


### Documentation

* document automated backups, Google Drive rclone setup, and restore steps ([aa6f25d](https://github.com/thalesgmartins/setrem-estagio-canis/commit/aa6f25d1c1c211821cd05340d227b95dcbbbdec6))

## [0.3.1](https://github.com/thalesgmartins/setrem-estagio-canis/compare/v0.3.0...v0.3.1) (2026-11-28)


### Bug Fixes

* fazendo qualquer coisa pra poder versionar acima ([9085178](https://github.com/thalesgmartins/setrem-estagio-canis/commit/9085178553652017947bfefb4c5441529533de45))

## [0.3.0](https://github.com/thalesgmartins/setrem-estagio-canis/compare/v0.2.0...v0.3.0) (2026-11-25)


### Features

* **media:** add interactive 1:1 square image cropper and 1080x1080 WebP standard ([b056865](https://github.com/thalesgmartins/setrem-estagio-canis/commit/b05686528a9e8a47adb635631e5f2434d867271c))
* **media:** add WebP downscaling for animal photos, stock images, and user avatars ([bc93bd0](https://github.com/thalesgmartins/setrem-estagio-canis/commit/bc93bd013b8ce8ca4ba57fada190114f3779187a))
* **ui:** polish foster-to-adoption flow, custom selects, light mode, and PT-BR orthography ([cfc3c09](https://github.com/thalesgmartins/setrem-estagio-canis/commit/cfc3c09c7169684608621e57ceb6b0b295573fb9))

## [0.2.0](https://github.com/thalesgmartins/setrem-estagio-canis/compare/v0.1.0...v0.2.0) (2026-11-24)


### Features

* **auth:** add JWT sessions, Google OAuth 2.0, RBAC approval, and user profile ([b0f1273](https://github.com/thalesgmartins/setrem-estagio-canis/commit/b0f1273384af998e60dfac8e57e050fed3713932))
* **db:** add SQLAlchemy 2.0 models, repositories, and Alembic initial migration ([663f4c0](https://github.com/thalesgmartins/setrem-estagio-canis/commit/663f4c0e36ac1a9b1dff427eafae4900e3463f7e))
* eu não sei exatamente tudo o que tem nesse commit, mas com certeza tem coisas ([52229eb](https://github.com/thalesgmartins/setrem-estagio-canis/commit/52229eb1e7c82c1d8413fe93328fa3bc8d702db5))
* **ui:** rebrand to Laika with SVG logo, dark mode redesign, public catalog, and finance ([777e52d](https://github.com/thalesgmartins/setrem-estagio-canis/commit/777e52dbdd5b3a839f62393b14682836501284d1))
* **ux:** refocus Laika on supplies, foster homes, adoptions, and full animal editing ([72402d1](https://github.com/thalesgmartins/setrem-estagio-canis/commit/72402d17e2f6dbea49b51c9852babd1acd3086bf))


### Bug Fixes

* **ci:** add httpx2 to dev dependencies and configure pytest-asyncio loop scope ([ad1fa4c](https://github.com/thalesgmartins/setrem-estagio-canis/commit/ad1fa4cdf80492c9b1c412542001f778b5549d42))


### Documentation

* document Laika architecture, clean DB reset, Docker volumes, and local Tailwind build ([3637184](https://github.com/thalesgmartins/setrem-estagio-canis/commit/3637184b72e7e37d78ec22b0848434047ce364a4))

## 0.1.0 (2026-09-25)


### Features

* Adicionando configuração básica de logs ([c55e040](https://github.com/thalesgmartins/setrem-estagio-canis/commit/c55e0401b7628c5a3688bb7f24467fc7cacb28d5))


### Bug Fixes

* Corrigido diretório dos pacotes do setuptools ([247301a](https://github.com/thalesgmartins/setrem-estagio-canis/commit/247301a3607eb33e7fc02065ea0f8b31d9f0dec5))
* trocando os '-' por '_' no diretorio do projeto ([f1289a2](https://github.com/thalesgmartins/setrem-estagio-canis/commit/f1289a28044363388d24c2188bd66be33b4a98e1))
