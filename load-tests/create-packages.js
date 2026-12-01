import {
  createOptions,
  createPackagePayload,
  postJson,
  setupPackageInputs,
} from './create-data-common.js';

export const options = createOptions();

export function setup() {
  return setupPackageInputs();
}

export default function (data) {
  postJson('/api/packages/', createPackagePayload(data), data.adminToken);
}
