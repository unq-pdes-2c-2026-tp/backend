import {
  createOptions,
  pickRandom,
  postJson,
  setupPurchaseInputs,
} from './create-data-common.js';

export const options = createOptions();

export function setup() {
  return setupPurchaseInputs();
}

export default function (data) {
  const selectedPackage = pickRandom(data.packages, 'package');
  postJson('/api/purchases/', { package: selectedPackage.id }, data.userToken);
}
