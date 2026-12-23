import { useMemo } from 'react';
import { useQuery } from '@tanstack/react-query';
import { api, resolveMode } from '../api/client';
import type { HealthStatus, Topology } from '../types/contracts';

export const useMode = () => useQuery({ queryKey: ['mode'], queryFn: resolveMode, staleTime: Infinity });

export const useAlerts = () => useQuery({ queryKey: ['alerts'], queryFn: api.alerts, refetchInterval: 3000 });
export const useFaults = () => useQuery({ queryKey: ['faults'], queryFn: api.faults, staleTime: 60_000 });
export const useSafety = () => useQuery({ queryKey: ['safety'], queryFn: api.safety, refetchInterval: 2000 });
export const useEval = () => useQuery({ queryKey: ['eval'], queryFn: api.evalResults, staleTime: 60_000 });

/** Static topology + live health map. References stay stable between polls (react-query structural sharing). */
export function usePlatformScene(): {
  topology: Topology | undefined;
  health: Record<string, HealthStatus>;
  live: boolean | undefined;
  isLoading: boolean;
  error: unknown;
  refetch: () => void;
} {
  const topo = useQuery({ queryKey: ['topology'], queryFn: api.topology, staleTime: 5 * 60_000, refetchOnWindowFocus: false });
  const h = useQuery({ queryKey: ['health'], queryFn: api.health, refetchInterval: 1500 });
  const health = useMemo(() => {
    const fromTopo: Record<string, HealthStatus> = {};
    topo.data?.nodes.forEach((n) => (fromTopo[n.id] = n.status));
    return h.data ? { ...fromTopo, ...h.data.nodes } : fromTopo;
  }, [topo.data, h.data]);
  return {
    topology: topo.data,
    health,
    live: h.data?.live,
    isLoading: topo.isLoading,
    error: topo.error ?? h.error,
    refetch: () => {
      void topo.refetch();
      void h.refetch();
    },
  };
}
