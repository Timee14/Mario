import Phaser from 'phaser';

/**
 * Super Mushroom upgrade entity that emerges from a '?' block,
 * patrols across platforms, and enlarges Mario on pickup.
 */
export default class Mushroom extends Phaser.Physics.Arcade.Sprite {
  constructor(scene, x, y) {
    super(scene, x, y, 'mushroom');

    scene.add.existing(this);
    scene.physics.add.existing(this);

    this.setSize(20, 22);
    this.setOffset(2, 2);
    this.setDepth(5);

    this.speed = 85;
    this.direction = 1;
    this.isCollected = false;
    this.isEmerging = true;

    // Disable physics while rising out of the '?' block
    this.body.enable = false;
    this.body.setAllowGravity(false);

    scene.tweens.add({
      targets: this,
      y: y - 30,
      duration: 320,
      ease: 'Cubic.easeOut',
      onComplete: () => {
        if (!this.active || this.isCollected) return;
        this.isEmerging = false;
        this.body.enable = true;
        this.body.setAllowGravity(true);
        this.setVelocityX(this.direction * this.speed);
      },
    });
  }

  update() {
    if (this.isCollected || this.isEmerging || !this.body || !this.body.enable) {
      return;
    }

    if (this.y > 600) {
      this.destroy();
      return;
    }

    if (this.body.blocked.left || this.body.touching.left) {
      this.direction = 1;
    } else if (this.body.blocked.right || this.body.touching.right) {
      this.direction = -1;
    }

    this.setVelocityX(this.direction * this.speed);
  }

  collect() {
    if (this.isCollected) return;
    this.isCollected = true;
    if (this.body) {
      this.body.enable = false;
    }
    this.destroy();
  }
}
