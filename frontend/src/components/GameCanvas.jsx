import React, { useEffect, useRef } from 'react';
import Phaser from 'phaser';
import { createGameConfig } from '../game/config.js';

/**
 * GameCanvas mounts and cleanly destroys a Phaser 3 game instance in React.
 * Keeps callback in a ref so parent state updates do not destroy the active game scene.
 */
export default function GameCanvas({ onRunCompleted }) {
  const containerRef = useRef(null);
  const onRunCompletedRef = useRef(onRunCompleted);

  useEffect(() => {
    onRunCompletedRef.current = onRunCompleted;
  }, [onRunCompleted]);

  useEffect(() => {
    let gameInstance = null;

    const forwardRunCompleted = (payload) => {
      if (onRunCompletedRef.current) {
        onRunCompletedRef.current(payload);
      }
    };

    if (containerRef.current) {
      while (containerRef.current.firstChild) {
        containerRef.current.removeChild(containerRef.current.firstChild);
      }

      const config = createGameConfig(containerRef.current);
      gameInstance = new Phaser.Game(config);
      gameInstance.events.on('run:completed', forwardRunCompleted);
    }

    return () => {
      if (gameInstance) {
        gameInstance.events.off('run:completed', forwardRunCompleted);
        gameInstance.destroy(true);
        gameInstance = null;
      }
    };
  }, []);

  return (
    <div
      ref={containerRef}
      id="phaser-game-container"
      style={{
        width: '100%',
        maxWidth: '800px',
        height: '450px',
        margin: '0 auto',
        backgroundColor: '#000000',
        borderRadius: '8px',
        overflow: 'hidden',
        boxShadow: '0 10px 30px rgba(0, 0, 0, 0.45)',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
      }}
    />
  );
}
