const LOCAL_USER_KEY = 'echo-line-local-user';

export interface AppUser {
    id: string;
    email: string;
    name: string;
    role: string;
}

const demoUser: AppUser = {
    id: 'local-admin',
    email: 'admin@echo-line.local',
    name: 'Administrateur Local',
    role: 'admin',
};

function canUseStorage() {
    return typeof window !== 'undefined' && typeof window.localStorage !== 'undefined';
}

export function getStoredUser(): AppUser | null {
    if (!canUseStorage()) return null;

    const rawUser = window.localStorage.getItem(LOCAL_USER_KEY);
    if (!rawUser) return null;

    try {
        return JSON.parse(rawUser) as AppUser;
    } catch {
        window.localStorage.removeItem(LOCAL_USER_KEY);
        return null;
    }
}

export function saveUser(user: AppUser = demoUser) {
    if (!canUseStorage()) return user;

    window.localStorage.setItem(LOCAL_USER_KEY, JSON.stringify(user));
    return user;
}

export function clearUser() {
    if (!canUseStorage()) return;
    window.localStorage.removeItem(LOCAL_USER_KEY);
}

export async function loginLocally() {
    const user = saveUser();
    window.location.href = '/dashboard';
    return user;
}

export async function logoutLocally() {
    clearUser();
    window.location.href = '/';
}

export async function getCurrentAppUser() {
    return getStoredUser();
}
