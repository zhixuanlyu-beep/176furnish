#!/usr/bin/env bash
set -euo pipefail
mkdir -p input
curl --max-time 30 --retry 1 -fLsS 'https://api.microservices.signify.com/api/configurator/v2/getPhotometricAssets/ies?id=910505100038&locale=en_AA' -o input/island.ies
curl --max-time 30 --retry 1 -fLsS 'https://www.ledvance.com/00_Free_To_Use/asset-13234291_ln_mr_600_4000k_1430lm.ies' -o input/mirror.ies
sha256sum -c <<'SUMS'
26513744467fe9440cc978cde5edad9ef0d90e31bdf4b9a1a6f04ab1995c182d  input/island.ies
27167ecdf36876f1b27ad795618546e0d1ec1ef70a78a8201e32b74f3363def3  input/mirror.ies
SUMS
