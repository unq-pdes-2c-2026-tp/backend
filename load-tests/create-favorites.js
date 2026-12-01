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
  postJson('/api/favorites/', { package: selectedPackage.id }, userToken);
}
