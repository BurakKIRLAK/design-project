/** Centralized API client and session token helpers. */

import {
  API_BASE_URL,
  API_V1_PREFIX,
  ERROR_CODES,
  HEADERS,
  HTTP_STATUS,
  STORAGE_KEYS,
} from "./constants.js";

/** Structured error matching backend ErrorResponse. */
export class ApiError extends Error {
  constructor({ status, code, message, details = null }) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

const apiLifecycleHandlers = {
  onDemoExpired: null,
  onDemoLimitReached: null,
  onUnauthorized: null,
};

/** Register global auth and demo error callbacks. */
export function setApiLifecycleHandlers(handlers) {
  Object.assign(apiLifecycleHandlers, handlers);
}

/** Read stored manager JWT token. */
export function getAuthToken() {
  return window.localStorage.getItem(STORAGE_KEYS.AUTH_TOKEN);
}

/** Persist or clear manager JWT token. */
export function setAuthToken(token) {
  if (token) {
    window.localStorage.setItem(STORAGE_KEYS.AUTH_TOKEN, token);
  } else {
    window.localStorage.removeItem(STORAGE_KEYS.AUTH_TOKEN);
  }
}

/** Read stored demo session ID. */
export function getDemoSessionId() {
  return window.localStorage.getItem(STORAGE_KEYS.DEMO_SESSION_ID);
}

/** Persist or clear demo session ID. */
export function setDemoSessionId(sessionId) {
  if (sessionId) {
    window.localStorage.setItem(STORAGE_KEYS.DEMO_SESSION_ID, sessionId);
  } else {
    window.localStorage.removeItem(STORAGE_KEYS.DEMO_SESSION_ID);
  }
}

/** Read last selected supermarket ID. */
export function getSavedStoreId() {
  return window.localStorage.getItem(STORAGE_KEYS.ACTIVE_STORE_ID);
}

/** Save active supermarket ID. */
export function setSavedStoreId(storeId) {
  if (storeId) {
    window.localStorage.setItem(STORAGE_KEYS.ACTIVE_STORE_ID, storeId);
  } else {
    window.localStorage.removeItem(STORAGE_KEYS.ACTIVE_STORE_ID);
  }
}

function buildAuthHeaders(extraHeaders = {}, skipAuth = false) {
  const headers = { ...extraHeaders };
  if (skipAuth) {
    return headers;
  }
  const token = getAuthToken();
  if (token) {
    headers[HEADERS.AUTHORIZATION] = `Bearer ${token}`;
    return headers;
  }
  const demoId = getDemoSessionId();
  if (demoId) {
    headers[HEADERS.DEMO_SESSION] = demoId;
  }
  return headers;
}

async function parseJsonSafe(response) {
  const text = await response.text();
  if (!text) {
    return null;
  }
  try {
    return JSON.parse(text);
  } catch {
    return null;
  }
}

/** Send API request with standard headers and error mapping. */
export async function apiRequest(path, options = {}) {
  const {
    method = "GET",
    body = null,
    headers = {},
    skipAuth = false,
    signal = undefined,
    suppressLifecycle = false,
  } = options;

  const finalHeaders = buildAuthHeaders(headers, skipAuth);
  const fetchOptions = { method, headers: finalHeaders, signal };
  if (body !== null) {
    finalHeaders[HEADERS.CONTENT_TYPE] = "application/json";
    fetchOptions.body = JSON.stringify(body);
  }

  let response;
  try {
    response = await window.fetch(`${API_BASE_URL}${API_V1_PREFIX}${path}`, fetchOptions);
  } catch (err) {
    if (err && err.name === "AbortError") {
      throw err;
    }
    throw new ApiError({
      status: 0,
      code: ERROR_CODES.NETWORK,
      message: "Unable to reach the server. Check your connection and try again.",
    });
  }

  const data = await parseJsonSafe(response);
  if (response.ok) {
    return data;
  }

  const code = data && data.code ? data.code : ERROR_CODES.HTTP;
  const message =
    data && data.message ? data.message : `Request failed with status ${response.status}.`;
  const apiError = new ApiError({
    status: response.status,
    code,
    message,
    details: data ? data.details : null,
  });

  if (!suppressLifecycle) {
    if (response.status === HTTP_STATUS.GONE || code === ERROR_CODES.DEMO_EXPIRED) {
      setDemoSessionId(null);
      if (apiLifecycleHandlers.onDemoExpired) {
        apiLifecycleHandlers.onDemoExpired(apiError);
      }
    } else if (code === ERROR_CODES.DEMO_LIMIT) {
      if (apiLifecycleHandlers.onDemoLimitReached) {
        apiLifecycleHandlers.onDemoLimitReached(apiError);
      }
    } else if (response.status === HTTP_STATUS.UNAUTHORIZED && getAuthToken()) {
      setAuthToken(null);
      if (apiLifecycleHandlers.onUnauthorized) {
        apiLifecycleHandlers.onUnauthorized(apiError);
      }
    }
  }

  throw apiError;
}

/** Fetch shared limits and rules from backend. */
export function fetchConfig() {
  return apiRequest("/config", { skipAuth: true });
}

/** Authenticate manager account and obtain JWT. */
export function loginManager(username, password) {
  return apiRequest("/auth/login", {
    method: "POST",
    body: { username, password },
    skipAuth: true,
    suppressLifecycle: true,
  });
}

/** Load current authenticated manager profile. */
export function fetchCurrentUser() {
  return apiRequest("/auth/me", { suppressLifecycle: true });
}

/** Start a fresh in-RAM demo session. */
export function createDemoSession() {
  return apiRequest("/demo/session", {
    method: "POST",
    skipAuth: true,
    suppressLifecycle: true,
  });
}

/** Check active demo session status. */
export function fetchDemoStatus() {
  return apiRequest("/demo/session");
}

/** Discard active demo session. */
export function deleteDemoSession() {
  return apiRequest("/demo/session", { method: "DELETE", suppressLifecycle: true });
}

/** List all stores for active actor. */
export function listStores() {
  return apiRequest("/stores");
}

/** Create new supermarket with dimensions. */
export function createStore(payload) {
  return apiRequest("/stores", { method: "POST", body: payload });
}

/** Fetch single supermarket details. */
export function getStore(supermarketId) {
  return apiRequest(`/stores/${encodeURIComponent(supermarketId)}`);
}

/** Add rectangular shelf to store. */
export function addShelf(supermarketId, payload) {
  return apiRequest(`/stores/${encodeURIComponent(supermarketId)}/shelves`, {
    method: "POST",
    body: payload,
  });
}

/** Update shelf label or rectangle coordinates. */
export function updateShelf(supermarketId, shelfNumber, payload) {
  return apiRequest(
    `/stores/${encodeURIComponent(supermarketId)}/shelves/${encodeURIComponent(shelfNumber)}`,
    { method: "PATCH", body: payload }
  );
}

/** Delete shelf with optional force flag. */
export function deleteShelf(supermarketId, shelfNumber, force = false) {
  const query = force ? "?force=true" : "";
  return apiRequest(
    `/stores/${encodeURIComponent(supermarketId)}/shelves/${encodeURIComponent(shelfNumber)}${query}`,
    { method: "DELETE" }
  );
}

/** Add product to shelf. */
export function addProduct(supermarketId, payload) {
  return apiRequest(`/stores/${encodeURIComponent(supermarketId)}/products`, {
    method: "POST",
    body: payload,
  });
}

/** Update product details or shelf. */
export function updateProduct(supermarketId, productId, payload) {
  return apiRequest(
    `/stores/${encodeURIComponent(supermarketId)}/products/${encodeURIComponent(productId)}`,
    { method: "PATCH", body: payload }
  );
}

/** Delete product from shelf. */
export function deleteProduct(supermarketId, productId) {
  return apiRequest(
    `/stores/${encodeURIComponent(supermarketId)}/products/${encodeURIComponent(productId)}`,
    { method: "DELETE" }
  );
}

/** Search store products with optional AbortSignal. */
export function searchProducts(supermarketId, queryText, { signal } = {}) {
  const params = new URLSearchParams({ q: queryText });
  return apiRequest(
    `/stores/${encodeURIComponent(supermarketId)}/products/search?${params.toString()}`,
    { signal }
  );
}

/** Move or rotate multiple shelves atomically. */
export function batchUpdateShelves(supermarketId, shelves) {
  return apiRequest(`/stores/${encodeURIComponent(supermarketId)}/shelves/batch-layout`, {
    method: "PATCH",
    body: { shelves },
  });
}

/** Clone store layout and optional products. */
export function cloneStore(supermarketId, payload) {
  return apiRequest(`/stores/${encodeURIComponent(supermarketId)}/clone`, {
    method: "POST",
    body: payload,
  });
}

/** Add architectural fixture to store. */
export function addFixture(supermarketId, payload) {
  return apiRequest(`/stores/${encodeURIComponent(supermarketId)}/fixtures`, {
    method: "POST",
    body: payload,
  });
}

/** Update architectural fixture properties. */
export function updateFixture(supermarketId, fixtureId, payload) {
  return apiRequest(
    `/stores/${encodeURIComponent(supermarketId)}/fixtures/${encodeURIComponent(fixtureId)}`,
    { method: "PATCH", body: payload }
  );
}

/** Delete architectural fixture from store. */
export function deleteFixture(supermarketId, fixtureId) {
  return apiRequest(
    `/stores/${encodeURIComponent(supermarketId)}/fixtures/${encodeURIComponent(fixtureId)}`,
    { method: "DELETE" }
  );
}

/** List saved shelf templates for active actor. */
export function listTemplates() {
  return apiRequest("/templates");
}

/** Create reusable shelf template. */
export function createTemplate(payload) {
  return apiRequest("/templates", { method: "POST", body: payload });
}

/** Delete shelf template by ID. */
export function deleteTemplate(templateId) {
  return apiRequest(`/templates/${encodeURIComponent(templateId)}`, { method: "DELETE" });
}