import type { HealthStatus } from '../types/contracts';

export const STATUS_HEX: Record<HealthStatus, string> = {
  healthy: '#3ddc97',
  degraded: '#ffb020',
  failing: '#ff3b5c',
};

export const PURPLE = '#8b3dff';
export const ORANGE = '#ff6200';

export interface SceneProps {
  topology: import('../types/contracts').Topology;
  health: Record<string, HealthStatus>;
  /** Node the investigating agent's scanner beam is on */
  scannerNode?: string | null;
  /** Nodes where scan markers were dropped, with number of scans */
  markers?: Record<string, number>;
  /** Causal chain, root cause -> alert, drawn as a glowing path */
  chain?: string[];
  selected?: string | null;
  onSelect?: (id: string | null) => void;
  autoRotate?: boolean;
  /** Hide labels for tiny embeds */
  compact?: boolean;
}
