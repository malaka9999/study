import {getApps, initializeApp} from 'firebase/app';
import {
  GoogleAuthProvider,
  getAuth,
  onAuthStateChanged,
  signInWithPopup,
  type User,
} from 'firebase/auth';
import firebaseConfig from '../../firebase-applet-config.json';

export const SCOPES = ['https://www.googleapis.com/auth/calendar.events.owned'];

const app = getApps().length > 0 ? getApps()[0] : initializeApp(firebaseConfig);
const auth = getAuth(app);

const provider = new GoogleAuthProvider();
for (const scope of SCOPES) {
  provider.addScope(scope);
}
provider.setCustomParameters({prompt: 'select_account'});

// In-memory ONLY access token caching (never stored in localStorage or sessionStorage).
let isSigningIn = false;
let cachedAccessToken: string | null = null;

export interface GoogleAuthSession {
  user: User;
  accessToken: string;
}

export function initGoogleAuth(
  onAuthSuccess?: (user: User, token: string) => void,
  onAuthSignedOut?: (restoredUser: User | null) => void,
) {
  return onAuthStateChanged(auth, (user: User | null) => {
    if (user) {
      if (cachedAccessToken) {
        onAuthSuccess?.(user, cachedAccessToken);
      } else if (!isSigningIn) {
        // Firebase session exists across reloads, but the OAuth access token is in-memory only.
        // Require a fresh sign-in click before claiming Google Calendar is connected & syncing.
        cachedAccessToken = null;
        onAuthSignedOut?.(user);
      }
    } else {
      cachedAccessToken = null;
      onAuthSignedOut?.(null);
    }
  });
}

export async function connectGoogleCalendar(): Promise<GoogleAuthSession> {
  try {
    isSigningIn = true;
    const result = await signInWithPopup(auth, provider);
    const credential = GoogleAuthProvider.credentialFromResult(result);
    if (!credential?.accessToken) {
      throw new Error('Google authorization succeeded, but no Calendar access token was returned.');
    }
    cachedAccessToken = credential.accessToken;
    return {user: result.user, accessToken: cachedAccessToken};
  } finally {
    isSigningIn = false;
  }
}

export function getAccessToken(): string | null {
  return cachedAccessToken;
}

export function clearAccessToken(): void {
  cachedAccessToken = null;
}

export async function disconnectGoogleCalendar(): Promise<void> {
  cachedAccessToken = null;
  await auth.signOut();
}
