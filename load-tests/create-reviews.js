import {
  createOptions,
  createUserAndLogin,
  pickRandom,
  postJson,
  setupExistingPackages,
} from './create-data-common.js';

export const options = createOptions();

export function setup() {
  return setupExistingPackages();
}

export default function (data) {
  const userToken = createUserAndLogin();
  const selectedPackage = pickRandom(data.packages, 'package');
  const purchase = postJson('/api/purchases/', { package: selectedPackage.id }, userToken);
  postJson('/api/reviews/', {
    package_purchase: purchase.id,
    score: Math.floor(Math.random() * 11),
    review: `Randomized load-test review ${Date.now().toString(36)}`,
  }, userToken);
}
