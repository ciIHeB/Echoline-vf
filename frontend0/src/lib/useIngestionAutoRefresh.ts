import { useEffect } from 'react';
import { ECHOLINE_AUTO_REFRESH_EVENT } from './api';

export function useIngestionAutoRefresh(refresh: () => void | Promise<void>, intervalMs = 30000) {
    useEffect(() => {
        const runRefresh = () => {
            void refresh();
        };

        const intervalId = window.setInterval(runRefresh, intervalMs);
        window.addEventListener(ECHOLINE_AUTO_REFRESH_EVENT, runRefresh);

        return () => {
            window.clearInterval(intervalId);
            window.removeEventListener(ECHOLINE_AUTO_REFRESH_EVENT, runRefresh);
        };
    }, [refresh, intervalMs]);
}
