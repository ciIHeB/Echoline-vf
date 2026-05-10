import { useEffect } from 'react';
import { loginLocally } from '../lib/appAuth';

export default function AuthCallback() {
    useEffect(() => {
        loginLocally();
    }, []);

    return (
        <div className="min-h-screen flex items-center justify-center">
            <div className="text-center">
                <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-blue-600 mx-auto mb-4"></div>
                <p className="text-gray-600">Processing authentication...</p>
            </div>
        </div>
    );
}
