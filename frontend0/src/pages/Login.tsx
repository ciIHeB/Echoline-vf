import { useState } from 'react';
import { Button } from '@/components/ui/button';
import { Loader2, Shield, Activity, Brain } from 'lucide-react';
import { loginLocally } from '../lib/appAuth';

const BG_IMAGE = 'https://mgx-backend-cdn.metadl.com/generate/images/554388/2026-03-20/4dc46336-e68b-4989-8cf7-a3584cabd9b3.png';
const AI_ICON = 'https://mgx-backend-cdn.metadl.com/generate/images/554388/2026-03-20/3dd1b834-30ab-4ca9-aebb-8967f80d5b2c.png';

export default function Login() {
    const [loading, setLoading] = useState(false);

    const handleLogin = async () => {
        setLoading(true);
        await loginLocally();
    };

    return (
        <div className="min-h-screen flex items-center justify-center relative overflow-hidden">
            {/* Background */}
            <div
                className="absolute inset-0 bg-cover bg-center"
                style={{ backgroundImage: `url(${BG_IMAGE})` }}
            />
            <div className="absolute inset-0 bg-[#0B1120]/85 backdrop-blur-sm" />

            {/* Login Card */}
            <div className="relative z-10 w-full max-w-md mx-4">
                <div className="bg-[#111827]/90 backdrop-blur-xl border border-[#374151] rounded-2xl p-8 shadow-2xl">
                    {/* Logo */}
                    <div className="flex flex-col items-center mb-8">
                        <div className="w-20 h-20 rounded-2xl overflow-hidden mb-4 border-2 border-blue-500/30 shadow-lg shadow-blue-500/20">
                            <img src={AI_ICON} alt="ECHO-LINE" className="w-full h-full object-cover" />
                        </div>
                        <h1 className="text-3xl font-bold text-white tracking-tight">ECHO-LINE</h1>
                        <p className="text-sm text-gray-400 mt-1 text-center">
                            Système Intelligent de Maintenance Prédictive
                        </p>
                    </div>

                    {/* Features */}
                    <div className="space-y-3 mb-8">
                        <div className="flex items-center gap-3 text-gray-300 text-sm">
                            <div className="w-8 h-8 rounded-lg bg-blue-500/20 flex items-center justify-center flex-shrink-0">
                                <Activity className="w-4 h-4 text-blue-400" />
                            </div>
                            <span>Monitoring réseau en temps réel</span>
                        </div>
                        <div className="flex items-center gap-3 text-gray-300 text-sm">
                            <div className="w-8 h-8 rounded-lg bg-emerald-500/20 flex items-center justify-center flex-shrink-0">
                                <Brain className="w-4 h-4 text-emerald-400" />
                            </div>
                            <span>Détection d'anomalies par IA</span>
                        </div>
                        <div className="flex items-center gap-3 text-gray-300 text-sm">
                            <div className="w-8 h-8 rounded-lg bg-amber-500/20 flex items-center justify-center flex-shrink-0">
                                <Shield className="w-4 h-4 text-amber-400" />
                            </div>
                            <span>Maintenance prédictive intelligente</span>
                        </div>
                    </div>

                    {/* Login Button */}
                    <Button
                        onClick={handleLogin}
                        disabled={loading}
                        className="w-full h-12 bg-blue-600 hover:bg-blue-700 text-white font-semibold text-base rounded-xl transition-all duration-200 shadow-lg shadow-blue-600/25"
                    >
                        {loading ? (
                            <>
                                <Loader2 className="w-5 h-5 mr-2 animate-spin" />
                                Connexion en cours...
                            </>
                        ) : (
                            'Se connecter'
                        )}
                    </Button>

                    <p className="text-xs text-gray-500 text-center mt-4">
                        Accès réservé aux administrateurs réseau
                    </p>
                </div>
            </div>
        </div>
    );
}
