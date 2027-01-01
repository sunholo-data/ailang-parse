/**
 * AILANG Parse — Firebase Auth + API Key Management
 *
 * Firebase Auth + API Key Management for AILANG Parse.
 * Auto-detects prod vs dev from hostname.
 *
 * Auth uses FirebaseUI — providers are configured in the Firebase console.
 * Adding a new provider (GitHub, Microsoft, etc.) only requires enabling it
 * in the console; no frontend changes needed.
 */
(function () {
  'use strict';

  // ── Environment detection ──
  // Override with ?env=dev|test|prod in URL, otherwise auto-detect from hostname
  var envParam = new URLSearchParams(window.location.search).get('env');
  var env = envParam || ((window.location.hostname === 'www.sunholo.com' || window.location.hostname === 'sunholo.com') ? 'prod' : 'dev');

  var ENV_CONFIG = {
    dev: {
      firebase: {
        apiKey: "AIzaSyDfYyF0UR5OaUGe9DWIx2nzcy625_txN1o",
        authDomain: "ailang-multivac-dev.firebaseapp.com",
        projectId: "ailang-multivac-dev",
        storageBucket: "ailang-multivac-dev.appspot.com",
        messagingSenderId: "812435936917",
        appId: "1:812435936917:web:2dcf2a315dfc7cb2b66d9c"
      },
      apiBase: 'https://ailang-dev-docparse-api-ejjw6zt3bq-ew.a.run.app'
    },
    test: {
      firebase: {
        apiKey: "AIzaSyDlP3j55f0tKp36ootL32ZVKyuO_a3tOag",
        authDomain: "ailang-multivac-test.firebaseapp.com",
        projectId: "ailang-multivac-test",
        storageBucket: "ailang-multivac-test.firebasestorage.app",
        messagingSenderId: "561862474304",
        appId: "1:561862474304:web:0ae7fce7db097377f17da5"
      },
      apiBase: 'https://ailang-test-docparse-api-rrmdhcxo4a-ew.a.run.app'
    },
    prod: {
      firebase: {
        apiKey: "AIzaSyBqHyoveqcGyL7LLnlvQ2FtHxdy6evXbHo",
        authDomain: "ailang-multivac.firebaseapp.com",
        projectId: "ailang-multivac",
        storageBucket: "ailang-multivac.appspot.com",
        messagingSenderId: "1032908249524",
        appId: "1:1032908249524:web:fb3aae1b3626df6b957ae1"
      },
      apiBase: 'https://ailang-docparse-api-ao6kuhcibq-ew.a.run.app'
    }
  };

  // Only @sunholo.com users can access non-prod environments
  var ENV_ALLOWED_DOMAINS = ['sunholo.com'];

  var envCfg = ENV_CONFIG[env] || ENV_CONFIG.dev;
  var firebaseConfig = envCfg.firebase;
  var API_BASE = envCfg.apiBase;

  var app = null;
  var auth = null;
  var currentUser = null;
  var uiInstance = null;

  // ── FirebaseUI Config ──
  // Add providers here to show them in the sign-in widget.
  // Enable matching providers in Firebase Console → Authentication → Sign-in method.
  // For email link: also enable "Email link (passwordless sign-in)" in the console.
  function getUiConfig() {
    // The URL Firebase sends in the magic link email — user lands back here
    var emailLinkUrl = window.location.origin + window.location.pathname;

    return {
      signInFlow: 'popup',
      tosUrl: 'https://www.sunholo.com/ailang-parse/terms.html',
      privacyPolicyUrl: 'https://www.sunholo.com/ailang-parse/privacy.html',
      signInOptions: [
        firebase.auth.GoogleAuthProvider.PROVIDER_ID,
        firebase.auth.GithubAuthProvider.PROVIDER_ID,
        {
          provider: firebase.auth.EmailAuthProvider.PROVIDER_ID,
          signInMethod: firebase.auth.EmailAuthProvider.EMAIL_LINK_SIGN_IN_METHOD,
          forceSameDevice: false,
          emailLinkSignIn: function () {
            return {
              url: emailLinkUrl,
              handleCodeInApp: true
            };
          }
        }
      ],
      callbacks: {
        signInSuccessWithAuthResult: function () { return false; } // stay on page
      }
    };
  }

  // ── Initialize ──
  function init() {
    if (typeof firebase === 'undefined') {
      console.warn('Firebase SDK not loaded — auth disabled');
      return;
    }
    try {
      app = firebase.initializeApp(firebaseConfig);
      auth = firebase.auth();
      // Sign-in lasts for this tab only. Moves an existing session over.
      auth.setPersistence(firebase.auth.Auth.Persistence.SESSION)
        .catch(function (err) { console.warn('Tab-only sign-in unavailable:', err.message); });
      auth.onAuthStateChanged(onAuthChange);

      // Handle email link sign-in callback (user clicked magic link)
      if (firebase.auth().isSignInWithEmailLink(window.location.href)) {
        var email = window.localStorage.getItem('emailForSignIn');
        if (!email) {
          email = window.prompt('Please enter your email to confirm sign-in:');
        }
        if (email) {
          firebase.auth().signInWithEmailLink(email, window.location.href)
            .then(function () { window.localStorage.removeItem('emailForSignIn'); })
            .catch(function (err) { console.error('Email link sign-in error:', err); });
        }
      }
    } catch (e) {
      console.warn('Firebase init failed:', e.message);
    }
  }

  // ── Auth State Change ──
  function onAuthChange(user) {
    currentUser = user;
    var dashPlaceholder = document.getElementById('dashboard-placeholder');
    var dashActive = document.getElementById('dashboard-active');
    var signinBtn = document.getElementById('signin-btn');

    // Header auth elements
    var headerAuth = document.getElementById('header-auth');
    var headerAvatar = document.getElementById('header-avatar');
    var headerUserName = document.getElementById('header-user-name');
    var headerUserEmail = document.getElementById('header-user-email');

    if (user) {
      // Non-prod env: verify user's email domain is allowed
      if (env !== 'prod' && envParam) {
        var emailDomain = (user.email || '').split('@')[1];
        if (ENV_ALLOWED_DOMAINS.indexOf(emailDomain) === -1) {
          console.warn('Unauthorized for ' + env + ' environment — redirecting to prod');
          auth.signOut();
          window.location.search = '';
          return;
        }
      }

      // Signed in — hide any FirebaseUI containers
      if (dashPlaceholder) dashPlaceholder.style.display = 'none';
      if (dashActive) {
        dashActive.style.display = 'block';
        var dashEmail = document.getElementById('dash-email');
        if (dashEmail) dashEmail.textContent = user.email || '';
        loadDashboard();
      }
      if (signinBtn) signinBtn.style.display = 'none';
      document.querySelectorAll('.dp-firebaseui-container').forEach(function (el) {
        el.style.display = 'none';
      });

      // Show avatar + name in header
      if (headerAuth) headerAuth.style.display = 'block';
      if (headerAvatar) {
        headerAvatar.src = user.photoURL || '';
        headerAvatar.style.display = user.photoURL ? 'block' : 'none';
      }
      if (headerUserName) headerUserName.textContent = user.displayName || user.email || '';
      if (headerUserEmail) headerUserEmail.textContent = user.email || '';

      // Fire-and-forget referral attribution. The API Explorer and pricing
      // pages sign people in and mint keys too, so a partner-referred visitor
      // who never opens the docparse dashboard must still be credited.
      claimReferral();
    } else {
      // Signed out — clear cached API key so it doesn't leak to another account
      sessionStorage.removeItem('dp_api_key');

      if (dashPlaceholder) dashPlaceholder.style.display = 'block';
      if (dashActive) dashActive.style.display = 'none';
      if (signinBtn) signinBtn.style.display = 'inline-flex';

      // Hide header auth
      if (headerAuth) {
        headerAuth.style.display = 'none';
        headerAuth.classList.remove('open');
      }
    }

    // Dispatch event for playground and other listeners
    window.dispatchEvent(new CustomEvent('dp-auth-change', { detail: { user: user } }));
  }

  // Close dropdown when clicking outside
  document.addEventListener('click', function (e) {
    var headerAuth = document.getElementById('header-auth');
    if (headerAuth && !headerAuth.contains(e.target)) {
      headerAuth.classList.remove('open');
    }
  });

  // ── Sign In (renders FirebaseUI into the nearest container) ──
  window.dpSignIn = function () {
    if (!auth) {
      alert('Firebase not loaded. Check your internet connection.');
      return;
    }
    if (typeof firebaseui === 'undefined') {
      alert('FirebaseUI not loaded. Check your internet connection.');
      return;
    }

    // Find or create the FirebaseUI container
    var container = document.getElementById('firebaseui-auth-container');
    if (!container) {
      // Insert below the sign-in panel
      var panel = document.getElementById('akp-signin');
      if (panel) {
        container = document.createElement('div');
        container.id = 'firebaseui-auth-container';
        container.className = 'dp-firebaseui-container';
        panel.appendChild(container);
      }
    }
    if (container) container.style.display = 'block';

    // Start FirebaseUI (reuse existing instance)
    if (!uiInstance) {
      uiInstance = new firebaseui.auth.AuthUI(auth);
    }
    if (uiInstance.isPendingRedirect()) {
      uiInstance.start('#firebaseui-auth-container', getUiConfig());
    } else {
      uiInstance.reset();
      uiInstance.start('#firebaseui-auth-container', getUiConfig());
    }
  };

  // ── Sign Out ──
  window.dpSignOut = function () {
    if (auth) auth.signOut();
  };

  // ── Get ID Token (for API calls) ──
  function getIdToken() {
    if (!currentUser) return Promise.reject(new Error('Not signed in'));
    return currentUser.getIdToken();
  }

  // ── Referral attribution (docparse design_docs/planned/referral_tracking.md) ──
  // components.js saves the first touch of a partner or campaign link:
  // localStorage.docparse_ref (bare ?ref= code), localStorage.docparse_attr
  // (JSON {ref?, utm_*?, landing?, at?}) and the dp_attr cookie on .sunholo.com
  // (same JSON, URI-encoded). At sign-in we hand it to the server once,
  // fire-and-forget; the server records it on the account (first write wins
  // permanently, no self-referral, unknown codes ignored). All three are
  // cleared only after the server confirms, so a failure retries on the next
  // sign-in. Same code as docparse/docs/js/firebase-app.js — keep the two in step.
  var DP_REF_RE = /^[a-z0-9-]{2,32}$/;
  var DP_UTM_KEYS = ['utm_source', 'utm_medium', 'utm_campaign', 'utm_content', 'utm_term'];
  var DP_ATTR_COOKIE_CLEAR = 'dp_attr=; Domain=.sunholo.com; Path=/; Max-Age=0; SameSite=Lax; Secure';

  function dpValidRef(v) { return (typeof v === 'string' && DP_REF_RE.test(v)) ? v : null; }
  function dpValidUtm(v) {
    return (typeof v === 'string' && v.length > 0 && v.length <= 100 && !/[<>"]/.test(v)) ? v : null;
  }
  function dpParseAttr(raw) {
    if (!raw) return null;
    try {
      var o = JSON.parse(raw);
      return (o && typeof o === 'object' && !Array.isArray(o)) ? o : null;
    } catch (e) { return null; }
  }
  function dpAttrCookie(cookieHeader) {
    var parts = String(cookieHeader || '').split(/;\s*/);
    for (var i = 0; i < parts.length; i++) {
      if (parts[i].indexOf('dp_attr=') === 0) {
        try { return dpParseAttr(decodeURIComponent(parts[i].slice(8))); } catch (e) { return null; }
      }
    }
    return null;
  }

  // Claim body {ref?, utm_*?, landing?}, or null when there is nothing to claim.
  //   ref:            docparse_attr.ref, else docparse_ref, else the cookie's ref
  //   utm_*, landing: docparse_attr, else the cookie
  // Every value is re-validated; `at` is never sent.
  function dpBuildClaimBody(storedAttr, storedRef, cookieHeader) {
    var attr = dpParseAttr(storedAttr);
    var cookieAttr = dpAttrCookie(cookieHeader);
    var src = attr || cookieAttr || {};
    var body = {};
    var ref = dpValidRef(attr && attr.ref) || dpValidRef(storedRef) || dpValidRef(cookieAttr && cookieAttr.ref);
    if (ref) body.ref = ref;
    var hasUtm = false;
    DP_UTM_KEYS.forEach(function (k) {
      var v = dpValidUtm(src[k]);
      if (v) { body[k] = v; hasUtm = true; }
    });
    if (!ref && !hasUtm) return null;
    if (typeof src.landing === 'string' && src.landing) body.landing = src.landing.slice(0, 200);
    return body;
  }
  window.dpBuildClaimBody = dpBuildClaimBody;

  function dpStorageGet(key) {
    try { return localStorage.getItem(key); } catch (e) { return null; }
  }
  function dpClearAttribution() {
    try { localStorage.removeItem('docparse_ref'); } catch (e) { /* ignore */ }
    try { localStorage.removeItem('docparse_attr'); } catch (e) { /* ignore */ }
    try { document.cookie = DP_ATTR_COOKIE_CLEAR; } catch (e) { /* ignore */ }
  }

  function claimReferral() {
    var body = null;
    try {
      body = dpBuildClaimBody(dpStorageGet('docparse_attr'), dpStorageGet('docparse_ref'), document.cookie);
    } catch (e) { /* never break sign-in */ }
    if (!body || !currentUser) return;
    currentUser.getIdToken().then(function (token) {
      return fetch(API_BASE + '/api/v1/referral/claim', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'Authorization': 'Bearer ' + token
        },
        body: JSON.stringify(body)
      });
    }).then(function (r) { return r.json(); })
      .then(function (data) {
        var result = typeof data.result === 'string' ? JSON.parse(data.result) : data;
        if (result.ok) {
          dpClearAttribution();
        } else {
          console.error('Referral claim not recorded:', result.error || result);
        }
      })
      .catch(function (err) {
        console.error('Referral claim failed (will retry on next sign-in):', err);
      });
  }

  // ── API Key Management ──
  // Generates a key via the device auth flow (3 steps, instant for logged-in users):
  //   1. POST /api/v1/auth/device       → get device_code + user_code
  //   2. POST /api/v1/auth/device/approve → approve with Firebase Bearer token
  //   3. Result includes api_key directly (no poll needed for signed-in users)
  // Returns Promise<{api_key, key_id, tier}>. Also keeps the key in this tab (sessionStorage).
  window.dpGenerateKeyAsync = function (label) {
    label = label || 'default';
    var idToken;

    return getIdToken().then(function (token) {
      idToken = token;
      return fetch(API_BASE + '/api/v1/auth/device', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ label: label, scope: 'parse' })
      });
    }).then(function (r) { return r.json(); })
      .then(function (data) {
        var result = typeof data.result === 'string' ? JSON.parse(data.result) : data;
        if (!result.device_code || !result.user_code) throw new Error('Failed to get device code');
        return fetch(API_BASE + '/api/v1/auth/device/approve', {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            'Authorization': 'Bearer ' + idToken
          },
          body: JSON.stringify({ userCode: result.user_code })
        });
      }).then(function (r) { return r.json(); })
      .then(function (data) {
        var result = typeof data.result === 'string' ? JSON.parse(data.result) : data;
        if (result.status === 'approved' && result.api_key) {
          sessionStorage.setItem('dp_api_key', result.api_key);
          return { api_key: result.api_key, key_id: result.key_id, tier: result.tier || 'free' };
        } else if (result.error) {
          throw new Error(result.error.message || JSON.stringify(result.error));
        } else {
          throw new Error('Unexpected response: ' + JSON.stringify(result));
        }
      });
  };

  // Dashboard-specific wrapper: generates key, shows modal, refreshes key list
  window.dpGenerateKey = function () {
    var labelInput = document.getElementById('key-label-input');
    var label = labelInput ? labelInput.value.trim() : 'default';
    if (!label) label = 'default';

    window.dpGenerateKeyAsync(label).then(function (result) {
      if (labelInput) labelInput.value = '';
      showKeyModal(result.api_key, result.key_id, result.tier);
      loadDashboard();
    }).catch(function (err) {
      alert('Error: ' + err.message);
    });
  };

  window.dpRevokeKey = function (keyId) {
    if (!confirm('Revoke key ' + keyId + '? This cannot be undone.')) return;
    var storedKey = sessionStorage.getItem('dp_api_key');
    if (!storedKey) { alert('No API key stored. Generate one first.'); return; }
    fetch(API_BASE + '/api/v1/keys/revoke', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ keyId: keyId, apiKey: storedKey })
    }).then(function (r) { return r.json(); })
      .then(function () { loadDashboard(); })
      .catch(function (err) { alert('Error: ' + err.message); });
  };

  // ── Load Dashboard Data ──
  function loadDashboard() {
    if (!currentUser) return;

    // Load usage for display (if we have a known keyId)
    var keysTable = document.getElementById('keys-table-body');
    if (keysTable) {
      keysTable.innerHTML = '<tr><td colspan="4" style="text-align:center;color:var(--text-muted);padding:20px">Loading...</td></tr>';
    }

    // List keys (authenticates via stored API key)
    var storedKey = sessionStorage.getItem('dp_api_key');
    if (!storedKey) {
      if (keysTable) {
        keysTable.innerHTML = '<tr><td colspan="4" style="text-align:center;color:var(--text-muted);padding:20px">No keys yet. Generate one below.</td></tr>';
      }
      return;
    }
    fetch(API_BASE + '/api/v1/keys/list', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ apiKey: storedKey })
    }).then(function (r) { return r.json(); })
      .then(function (data) {
        var result = typeof data.result === 'string' ? JSON.parse(data.result) : data;
        if (keysTable) {
          if (result.keys && Array.isArray(result.keys) && result.keys.length > 0) {
            keysTable.innerHTML = result.keys.map(function (k) {
              var isActive = k.active === true || k.active === 'true';
              return '<tr>' +
                '<td>' + (k.label || '-') + '</td>' +
                '<td><code>' + (k.keyId || '-') + '</code></td>' +
                '<td>' + (isActive ? '<span style="color:var(--success)">Active</span>' : '<span style="color:var(--text-muted)">Revoked</span>') + '</td>' +
                '<td>' + (isActive ? '<button class="dp-btn dp-btn--ghost" style="font-size:12px;padding:4px 10px" onclick="dpRevokeKey(\'' + k.keyId + '\')">Revoke</button>' : '') + '</td>' +
                '</tr>';
            }).join('');
          } else {
            keysTable.innerHTML = '<tr><td colspan="4" style="text-align:center;color:var(--text-muted);padding:20px">No keys yet. Generate one below.</td></tr>';
          }
        }
      }).catch(function (err) {
        if (keysTable) {
          keysTable.innerHTML = '<tr><td colspan="4" style="text-align:center;color:var(--text-muted);padding:20px">' + err.message + '</td></tr>';
        }
      });
  }

  // ── Key Modal ──
  function showKeyModal(key, keyId, tier) {
    var modal = document.getElementById('key-modal');
    var keyDisplay = document.getElementById('key-display');
    if (modal && keyDisplay) {
      keyDisplay.textContent = key;
      modal.style.display = 'flex';
    }
  }

  window.dpCloseKeyModal = function () {
    var modal = document.getElementById('key-modal');
    if (modal) modal.style.display = 'none';
  };

  window.dpCopyKey = function () {
    var keyDisplay = document.getElementById('key-display');
    if (keyDisplay && navigator.clipboard) {
      navigator.clipboard.writeText(keyDisplay.textContent).then(function () {
        var btn = document.getElementById('copy-key-btn');
        if (btn) { btn.textContent = 'Copied!'; setTimeout(function () { btn.textContent = 'Copy'; }, 2000); }
      });
    }
  };

  // ── Exposed helpers for playground ──
  window.dpGetCurrentUser = function () { return currentUser; };
  window.dpGetIdToken = function () { return getIdToken(); };
  window.dpListKeysAsync = function () {
    var storedKey = sessionStorage.getItem('dp_api_key');
    if (!storedKey) return Promise.reject(new Error('No API key stored. Generate one first.'));
    return fetch(API_BASE + '/api/v1/keys/list', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ apiKey: storedKey })
    }).then(function (r) { return r.json(); })
      .then(function (data) {
        var result = typeof data.result === 'string' ? JSON.parse(data.result) : data;
        return (result.keys && Array.isArray(result.keys)) ? result.keys : [];
      });
  };

  // ── Init on load ──
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
