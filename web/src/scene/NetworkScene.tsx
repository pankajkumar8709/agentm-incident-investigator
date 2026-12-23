import { memo, Suspense, useEffect, useMemo, useState } from 'react';
import { Canvas } from '@react-three/fiber';
import { OrbitControls, PerformanceMonitor, Stars } from '@react-three/drei';
import { Bloom, EffectComposer, Vignette } from '@react-three/postprocessing';
import * as THREE from 'three';
import { computeLayout } from './layout';
import { createGeoms, disposeGeoms, Hub } from './Hub';
import { Routes } from './Routes';
import { ChainPath, ScannerBeam } from './Agent';
import type { SceneProps } from './theme';

function Ground() {
  const grid = useMemo(() => {
    const g = new THREE.GridHelper(44, 44, '#4d148c', '#1b1233');
    (g.material as THREE.Material).transparent = true;
    (g.material as THREE.Material).opacity = 0.55;
    return g;
  }, []);
  useEffect(
    () => () => {
      grid.geometry.dispose();
      (grid.material as THREE.Material).dispose();
    },
    [grid],
  );
  return (
    <group position={[0, -0.6, 2]}>
      <primitive object={grid} />
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, -0.02, 0]}>
        <circleGeometry args={[26, 64]} />
        <meshBasicMaterial color="#0a0716" transparent opacity={0.85} />
      </mesh>
    </group>
  );
}

function SceneContents({ topology, health, scannerNode, markers, chain, selected, onSelect, compact }: SceneProps) {
  const geoms = useMemo(() => createGeoms(), []);
  useEffect(() => () => disposeGeoms(geoms), [geoms]);
  const layout = useMemo(() => computeLayout(topology), [topology]);

  return (
    <>
      <color attach="background" args={['#07060d']} />
      <fog attach="fog" args={['#07060d', 26, 60]} />
      <ambientLight intensity={0.5} />
      <directionalLight position={[6, 12, 8]} intensity={0.9} color="#c8a8ff" />
      <pointLight position={[-10, 6, -6]} intensity={30} color="#ff6200" distance={28} />
      <Stars radius={70} depth={30} count={900} factor={3} fade speed={0.4} />
      <Ground />
      <Routes edges={topology.edges} layout={layout} health={health} />
      {topology.nodes.map((n, i) => (
        <Hub
          key={n.id}
          node={n}
          pos={layout[n.id]}
          status={health[n.id] ?? n.status}
          geoms={geoms}
          selected={selected === n.id}
          scanned={scannerNode === n.id}
          markerCount={markers?.[n.id] ?? 0}
          phase={i * 0.9}
          compact={!!compact}
          onSelect={onSelect}
        />
      ))}
      <ChainPath chain={chain} layout={layout} />
      <ScannerBeam target={scannerNode} layout={layout} />
    </>
  );
}

function NetworkSceneImpl(props: SceneProps) {
  const [dpr, setDpr] = useState(1.5);
  return (
    <Canvas
      dpr={[1, dpr]}
      camera={{ position: [0, 12.5, 19], fov: 42 }}
      gl={{ antialias: false, powerPreference: 'high-performance' }}
      onPointerMissed={() => props.onSelect?.(null)}
      aria-label="3D logistics network of the data platform"
      tabIndex={0}
    >
      <PerformanceMonitor onDecline={() => setDpr(1)} onIncline={() => setDpr(1.5)} />
      <Suspense fallback={null}>
        <SceneContents {...props} />
        <EffectComposer multisampling={0}>
          <Bloom intensity={0.95} luminanceThreshold={0.35} luminanceSmoothing={0.2} mipmapBlur />
          <Vignette eskil={false} offset={0.2} darkness={0.7} />
        </EffectComposer>
      </Suspense>
      <OrbitControls
        enableDamping
        dampingFactor={0.08}
        autoRotate={props.autoRotate ?? true}
        autoRotateSpeed={0.35}
        minDistance={9}
        maxDistance={34}
        maxPolarAngle={Math.PI / 2.15}
        target={[0, 0, 1]}
      />
    </Canvas>
  );
}

export default memo(NetworkSceneImpl);
