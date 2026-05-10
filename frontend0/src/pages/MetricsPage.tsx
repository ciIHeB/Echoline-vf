import { useState, useEffect } from 'react';
import Login from './Login';
import { DashboardLayout } from './Dashboard';
import MetricHistory from './MetricHistory';
import { getCurrentAppUser, logoutLocally, type AppUser } from '../lib/appAuth';

export default function MetricsPage() {
    const [user, setUser] = useState<AppUser | null>(null);
    const [loading, setLoading] = useState(true);

    useEffect(() => {
        checkAuth();
    }, []);

    const checkAuth = async () => {
        try {
            const currentUser = await getCurrentAppUser();
            setUser(currentUser);
        } catch {
            setUser(null);
        } finally {
            setLoading(false);
        }
    };

    const handleLogout = async () => {
        await logoutLocally();
    };

    if (loading) {
        return (
            <div className="min-h-screen bg-[#0B1120] flex items-center justify-center">
                <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-blue-500 mx-auto" />
            </div>
        );
    }

    if (!user) return <Login />;

    return (
        <DashboardLayout onLogout={handleLogout}>
            <MetricHistory />
        </DashboardLayout>
    );
}
