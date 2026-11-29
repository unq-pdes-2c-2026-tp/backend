import { createOptions, loginAdmin, postJson, uniqueSuffix } from './create-data-common.js';

export const options = createOptions();

export function setup() {
  return { adminToken: loginAdmin() };
}

export default function (data) {
  const suffix = uniqueSuffix();
  postJson('/api/agencies/', {
    name: `Load Agency ${suffix}`,
  }, data.adminToken);
}
