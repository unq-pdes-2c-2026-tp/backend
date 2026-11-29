import http from 'k6/http';
import { check } from 'k6';

const configuredBaseUrl = __ENV.BASE_URL || 'http://localhost:4000';
let baseUrlEnd = configuredBaseUrl.length;
while (baseUrlEnd > 0 && configuredBaseUrl[baseUrlEnd - 1] === '/') {
  baseUrlEnd -= 1;
}
export const baseUrl = configuredBaseUrl.slice(0, baseUrlEnd);

const adminEmail = __ENV.LOAD_TEST_ADMIN_EMAIL || 'admin@gmail.com';
const adminPassword = __ENV.LOAD_TEST_ADMIN_PASSWORD || 'admin';
const userEmail = __ENV.LOAD_TEST_USER_EMAIL || 'user@gmail.com';
const userPassword = __ENV.LOAD_TEST_USER_PASSWORD || 'user';
const jsonHeaders = { 'Content-Type': 'application/json' };

export function createOptions() {
  return {
    stages: [
      { duration: '1m', target: 5 },
      { duration: '1m', target: 10 },
      { duration: '1m', target: 20 },
      { duration: '1m', target: 40 },
      { duration: '1m', target: 0 },
    ],
    thresholds: {
      http_req_duration: ['p(95)<1000', 'p(99)<2000'],
      http_req_failed: ['rate<0.01'],
      checks: ['rate>0.99'],
    },
  };
}

export function login(email, password) {
  const response = http.post(
    `${baseUrl}/api/login/`,
    JSON.stringify({ email, password }),
    { headers: jsonHeaders, tags: { endpoint: '/api/login/' } },
  );
  expectStatus(response, 200, 'POST /api/login/');

  const token = response.headers.Authorization || response.headers.authorization;
  if (!token) {
    throw new Error('POST /api/login/ did not return an authorization token.');
  }
  return token;
}

export function loginAdmin() {
  return login(adminEmail, adminPassword);
}

export function loginDefaultUser() {
  return login(userEmail, userPassword);
}

export function getCollection(path, token) {
  const response = http.get(`${baseUrl}${path}`, {
    headers: authHeaders(token),
    tags: { endpoint: path },
  });
  expectStatus(response, 200, `GET ${path}`);

  const body = response.json();
  if (Array.isArray(body)) {
    return body;
  }
  if (body && Array.isArray(body.results)) {
    return body.results;
  }
  throw new Error(`GET ${path} did not return a collection.`);
}

export function postJson(path, payload, token) {
  const headers = token ? authHeaders(token) : {};
  headers['Content-Type'] = 'application/json';
  const response = http.post(`${baseUrl}${path}`, JSON.stringify(payload), {
    headers,
    tags: { endpoint: path },
  });
  expectStatus(response, 201, `POST ${path}`);
  return response.json();
}

export function pickRandom(items, label) {
  if (!items.length) {
    throw new Error(`Cannot select ${label}: no values are available.`);
  }
  return items[Math.floor(Math.random() * items.length)];
}

export function pickByIteration(items, label) {
  if (!items.length) {
    throw new Error(`Cannot select ${label}: no values are available.`);
  }
  return items[((__VU - 1) + __ITER) % items.length];
}

export function uniqueSuffix() {
  return `${Date.now().toString(36)}-${__VU}-${__ITER}-${Math.floor(Math.random() * 1e8).toString(36)}`;
}

export function createEndUser() {
  const suffix = uniqueSuffix();
  const payload = {
    name: `Load User ${suffix}`,
    email: `load-${suffix}@example.test`,
    password: `Load-${suffix}-pass`,
    user_type: 1,
  };
  postJson('/api/users/', payload);
  return payload;
}

export function setupPackageInputs() {
  const adminToken = loginAdmin();
  const agencies = getCollection('/api/agencies/', adminToken);
  const hotels = getCollection('/api/hotels/', adminToken);
  const flights = getCollection('/api/flights/', adminToken);
  const roundTrips = buildRoundTrips(flights);

  if (!agencies.length) {
    throw new Error('Package creation requires at least one agency.');
  }
  if (!hotels.length) {
    throw new Error('Package creation requires at least one hotel.');
  }
  if (!roundTrips.length) {
    throw new Error('Package creation requires a valid outbound/return flight pair.');
  }

  return { adminToken, agencies, hotels, roundTrips };
}

export function createPackagePayload(data) {
  const agency = pickByIteration(data.agencies, 'agency');
  const hotel = pickRandom(data.hotels, 'hotel');
  const roundTrip = pickRandom(data.roundTrips, 'round trip');
  const suffix = uniqueSuffix();

  return {
    agency: agency.id,
    hotel: hotel.id,
    origin: hotel.city,
    outbound_flight_id: roundTrip.outbound.id,
    outbound_flight_date: flightDateTime(roundTrip.outbound),
    return_flight_id: roundTrip.returning.id,
    return_flight_date: flightDateTime(roundTrip.returning),
    name: `Load Package ${suffix}`,
    description: `Randomized load-test package ${suffix}`,
    price: String(Math.floor(Math.random() * 400000) + 50000),
  };
}

export function setupPurchaseInputs() {
  const adminToken = loginAdmin();
  const packages = getCollection('/api/packages/', adminToken);
  if (!packages.length) {
    throw new Error('Purchase creation requires at least one package.');
  }

  return { packages, userToken: loginDefaultUser() };
}

export function setupExistingPackages() {
  const adminToken = loginAdmin();
  const packages = getCollection('/api/packages/', adminToken);
  if (!packages.length) {
    throw new Error('This workload requires at least one package.');
  }
  return { packages };
}

export function createUserAndLogin() {
  const user = createEndUser();
  return login(user.email, user.password);
}

function authHeaders(token) {
  return { Authorization: `Token ${token}` };
}

function expectStatus(response, expectedStatus, label) {
  const passed = check(response, {
    [`${label} returns HTTP ${expectedStatus}`]: (result) =>
      result.status === expectedStatus,
  });
  if (!passed) {
    throw new Error(`${label} failed with HTTP ${response.status}.`);
  }
}

function buildRoundTrips(flights) {
  const flightsByRoute = {};
  for (const flight of flights) {
    if (!flight.origen || !flight.destino) {
      continue;
    }
    const route = `${flight.origen.toLowerCase()}|${flight.destino.toLowerCase()}`;
    flightsByRoute[route] = flightsByRoute[route] || [];
    flightsByRoute[route].push(flight);
  }

  const roundTrips = [];
  for (const outbound of flights) {
    if (!outbound.origen || !outbound.destino) {
      continue;
    }
    const reverseRoute = `${outbound.destino.toLowerCase()}|${outbound.origen.toLowerCase()}`;
    const outboundTime = flightTimestamp(outbound);
    const possibleReturns = (flightsByRoute[reverseRoute] || []).filter(
      (flight) =>
        flight.id !== outbound.id && flightTimestamp(flight) > outboundTime,
    );
    if (possibleReturns.length) {
      roundTrips.push({
        outbound,
        returning: pickRandom(possibleReturns, 'return flight'),
      });
    }
  }
  return roundTrips;
}

function flightTimestamp(flight) {
  const time = String(flight.hora || '00:00:00');
  const normalizedTime = time.length === 5 ? `${time}:00` : time;
  const timestamp = new Date(`${flight.fecha}T${normalizedTime}-03:00`).getTime();
  if (Number.isNaN(timestamp)) {
    throw new Error(`Flight ${flight.id} has an invalid date or time.`);
  }
  return timestamp;
}

function flightDateTime(flight) {
  const time = String(flight.hora || '00:00:00');
  const normalizedTime = time.length === 5 ? `${time}:00` : time;
  return `${flight.fecha}T${normalizedTime}-03:00`;
}
