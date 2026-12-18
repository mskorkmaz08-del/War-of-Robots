using UnityEngine;

namespace RobotArena
{
    /// <summary>Base for all robot weapons.</summary>
    [RequireComponent(typeof(RobotCommands))]
    public abstract class Weapon : MonoBehaviour, IDisableOnDeath
    {
        public enum Slot { Primary, Special }

        public string displayName = "Weapon";
        public Slot slot = Slot.Primary;
        public Transform[] muzzles = new Transform[0];
        public float cooldown = 1f;
        [Tooltip("Unused since the gunnery rework: shots never bend toward targets.")]
        public float aimAssist = 8f;
        [Tooltip("Extra random inaccuracy in degrees on top of the aiming circle.")]
        public float spread;
        public Color color = new Color(1f, 0.6f, 0.2f);

        protected Turret turret;
        protected Damageable owner;
        protected RobotCommands commands;
        protected Rigidbody body;
        protected float lastFire = -999f;
        int muzzleIndex;

        [Tooltip("Rounds per magazine. 0 = no magazine (lasers, plasma, specials fire on their own recharge).")]
        public int magazine;
        [Tooltip("Seconds to reload a full magazine.")]
        public float reloadTime = 3f;

        /// <summary>Rounds left in the magazine (only meaningful when magazine > 0).</summary>
        public int Ammo { get; protected set; }
        public bool HasMagazine => magazine > 0;
        public bool Reloading => HasMagazine && Time.time < reloadEnd;
        public float Reload01 => Reloading ? 1f - (reloadEnd - Time.time) / Mathf.Max(0.01f, reloadTime) : 1f;
        public float Ammo01 => HasMagazine ? (Reloading ? Reload01 : Ammo / (float)magazine) : 1f;
        float reloadEnd = -1f;
        bool reloadPending;

        float Cooldown => cooldown / Mathf.Max(0.1f, RateMul);
        public float Ready01 => Mathf.Clamp01((Time.time - lastFire) / Mathf.Max(0.01f, Cooldown));
        public bool IsReady => Time.time >= lastFire + Cooldown && !Reloading;
        bool? isPlayer;
        protected bool IsPlayer => isPlayer ??= GetComponent<RobotInput>() != null;

        protected virtual void Awake()
        {
            turret = GetComponent<Turret>();
            owner = GetComponent<Damageable>();
            commands = GetComponent<RobotCommands>();
            body = GetComponent<Rigidbody>();
            Magazines.Configure(this);
            Ammo = magazine;
        }

        /// <summary>Jammed by an EMP until then: the trigger does nothing.</summary>
        [System.NonSerialized] public float JammedUntil = -1f;
        /// <summary>Superpowers: fire and reload rate multiplier (overdrive).</summary>
        [System.NonSerialized] public float RateMul = 1f;
        public bool Jammed => Time.time < JammedUntil;

        /// <summary>Jams the trigger until then (EMP) and kills a charge in progress. Never shortens a jam.</summary>
        public void Jam(float until)
        {
            JammedUntil = Mathf.Max(JammedUntil, until);
            CancelCharge();
        }

        /// <summary>Weapons that charge before they fire drop the charge (an EMP hit them mid-charge).</summary>
        protected virtual void CancelCharge() { }

        protected bool Triggered => !Jammed && (slot == Slot.Primary ? commands.primary : commands.special);

        protected virtual void Update()
        {
            TickMagazine();
            if (Triggered && IsReady)
            {
                lastFire = Time.time;
                if (owner != null) owner.DropShield();
                Fire();
                UseRound();
            }
        }

        // =====================================================================
        // Aiming circle
        // =====================================================================

        Gunnery.Spec gun;
        bool gunKnown;
        float dispersion = -1f;
        Vector3 lastGunFwd;
        bool hasLastGunFwd;
        float swingRate;

        /// <summary>How this gun aims (accuracy, settle time, shell speed).</summary>
        public Gunnery.Spec Gun
        {
            get
            {
                if (!gunKnown) { gun = Gunnery.For(this); gunKnown = true; }
                return gun;
            }
        }

        /// <summary>Radius of the aiming circle now, in degrees. Shots land inside it.</summary>
        public float Dispersion => dispersion < 0f ? Gun.max * 0.5f : dispersion;
        /// <summary>0 = wide open, 1 = fully aimed.</summary>
        public float Aimed01 => Gun.None ? 1f : Mathf.Clamp01(1f - (Dispersion - Gun.aimed) / Mathf.Max(0.01f, Gun.max * 0.35f));
        /// <summary>Seconds until the next shot can go (reload or magazine).</summary>
        public float ReloadLeft => Reloading ? Mathf.Max(0f, reloadEnd - Time.time) : Mathf.Max(0f, lastFire + Cooldown - Time.time);

        protected virtual void Start()
        {
            // The main gun tells the turret how fast its shells fly, so it elevates for range.
            if (slot == Slot.Primary && turret != null && !Gun.None)
            {
                turret.projectileSpeed = Gun.speed;
                turret.compensateGravity = Gun.gravity;
            }
        }

        /// <summary>
        /// The circle opens up while the robot walks or drives, while its guns swing (turning,
        /// tracking, the sway of a stride) and with each shot, then shrinks back when it holds
        /// steady. Same for the player and the AI.
        /// </summary>
        void LateUpdate()
        {
            var g = Gun;
            if (g.None) return;
            float dt = Time.deltaTime;
            if (dt <= 0f) return;
            Vector3 fwd = turret != null ? turret.GunForward : transform.forward;
            if (hasLastGunFwd)
            {
                float rate = Vector3.Angle(lastGunFwd, fwd) / dt;
                swingRate = Mathf.Lerp(swingRate, rate, 1f - Mathf.Exp(-12f * dt));
            }
            lastGunFwd = fwd;
            hasLastGunFwd = true;
            float speed = 0f;
            if (body != null)
            {
                Vector3 v = Compat.GetVelocity(body);
                speed = new Vector2(v.x, v.z).magnitude;
            }
            // A giant's stride rocks the guns a little even when it stands: ignore tiny sway.
            float swing = Mathf.Max(0f, swingRate - 4f);
            float wanted = Mathf.Min(g.max, g.aimed + g.move * Mathf.Max(0f, speed - 0.6f) + g.swing * swing);
            if (dispersion < 0f) dispersion = g.max * 0.5f;
            if (wanted > dispersion) dispersion = Mathf.Lerp(dispersion, wanted, 1f - Mathf.Exp(-14f * dt));
            else dispersion = wanted + (dispersion - wanted) * Mathf.Exp(-3f / Mathf.Max(0.2f, g.aimTime) * dt);
        }

        /// <summary>Each shot kicks the aim open.</summary>
        protected void Bloom(float k = 1f)
        {
            var g = Gun;
            if (g.None) return;
            dispersion = Mathf.Min(g.max, Dispersion + g.shot * k);
        }

        protected virtual void OnEnable() { Ammo = magazine; reloadEnd = -1f; reloadPending = false; }

        /// <summary>
        /// Guns with a magazine reload on their own: when it runs dry, or quietly
        /// topping up after a couple of seconds without firing.
        /// </summary>
        protected void TickMagazine()
        {
            if (!HasMagazine) return;
            if (reloadPending && !Reloading)
            {
                reloadPending = false;
                Ammo = magazine;
                if (IsPlayer && muzzles.Length > 0 && muzzles[0] != null)
                    GameAudio.Play(Sfx.MetalHit, muzzles[0].position, 0.35f, 1.35f);
            }
            if (!Reloading && Ammo < magazine && !Triggered && Time.time - lastFire > 2.5f)
                StartReload();
        }

        /// <summary>Takes one round; starts the reload when the magazine is empty.</summary>
        protected void UseRound()
        {
            if (!HasMagazine) return;
            Ammo = Mathf.Max(0, Ammo - 1);
            if (Ammo == 0) StartReload();
        }

        public void StartReload()
        {
            if (!HasMagazine || Reloading || Ammo >= magazine) return;
            // A partly used magazine reloads faster than an empty one.
            float k = Mathf.Lerp(0.5f, 1f, 1f - Ammo / (float)magazine);
            reloadEnd = Time.time + reloadTime * k / Mathf.Max(0.1f, RateMul);
            reloadPending = true;
            if (muzzles.Length > 0 && muzzles[0] != null)
                GameAudio.Play(Sfx.Servo, muzzles[0].position, IsPlayer ? 0.06f : 0.03f, 0.8f);
        }

        protected abstract void Fire();


        protected Transform NextMuzzle()
        {
            if (muzzles.Length == 0) return transform;
            var m = muzzles[muzzleIndex % muzzles.Length];
            muzzleIndex++;
            return m != null ? m : transform;
        }

        /// <summary>
        /// Where a shot from this muzzle goes: along the guns as they point now (they may
        /// still be swinging toward the crosshair), converging on the range they are set to,
        /// scattered inside the aiming circle. No bending toward targets: a bad aim misses.
        /// </summary>
        protected Vector3 AimDirection(Transform muzzle)
        {
            Vector3 dir = muzzle.forward;
            if (turret != null)
            {
                Vector3 origin = turret.GunOrigin;
                Vector3 gunFwd = turret.GunForward;
                if (!Gun.gravity && turret.compensateGravity)
                {
                    // The arms are raised for the main gun's dropping shells; a straight-shooting
                    // gun on the same arms (a railgun special on a grenade robot) would sail over
                    // the crosshair. Take that elevation back out: the same lag and swing as the
                    // arms, minus the lift.
                    Vector3 toGun = turret.GunAimPoint - origin, toAim = turret.AimPoint - origin;
                    if (toGun.sqrMagnitude > 1f && toAim.sqrMagnitude > 1f)
                        gunFwd = Quaternion.FromToRotation(toGun, toAim) * gunFwd;
                }
                Vector3 p = origin + gunFwd * turret.GunRange;
                Vector3 to = p - muzzle.position;
                // A muzzle right at (or past) the convergence point just fires along the guns.
                dir = to.sqrMagnitude > 4f && Vector3.Dot(to, gunFwd) > 0f ? to.normalized : gunFwd;
            }
            if (!Gun.None) dir = Gunnery.Scatter(dir, Dispersion);
            if (spread > 0f)
                dir = Quaternion.AngleAxis(Random.Range(-spread, spread), Random.onUnitSphere) * dir;
            return dir.normalized;
        }

        protected void Recoil(Vector3 dir, Vector3 at, float speedChange)
        {
            if (body == null) return;
            // A giant absorbs its own recoil: a small push through the centre of mass, no rocking.
            // Lighter machines feel it more (a 50 t Titan as before).
            body.AddForce(-dir * speedChange * 0.15f * Explosions.RobotPush(body), ForceMode.VelocityChange);
        }

        /// <summary>
        /// The weight of a shot. The player's view kicks (up degrees, sideways degrees, metres
        /// back; visual only, the aim ignores it) and the upper body rocks back on its waist
        /// (<paramref name="torso"/> = degrees per second of pitch climb; every robot, so you
        /// see enemies' big guns buck too). Off with ?kick=0.
        /// </summary>
        protected void ShotWeight(Transform muzzle, float up, float sideways, float back, float torso)
        {
            if (!FollowCamera.ShotWeight) return;
            float side = 0f;
            if (turret != null && turret.yawPivot != null && muzzle != null)
                side = Mathf.Sign(Vector3.Dot(muzzle.position - turret.yawPivot.position, turret.yawPivot.right));
            if (IsPlayer) FollowCamera.Kick(up, sideways * side, back);
            if (torso > 0f && turret != null)
            {
                float m = body != null ? Mathf.Clamp(Mathf.Sqrt(30000f / Mathf.Max(5000f, body.mass)), 0.5f, 1.3f) : 1f;
                // Pitch back, and a gun on one arm twists and rolls the torso toward that side.
                turret.Flinch(new Vector3(-torso, side * torso * 0.18f, side * torso * 0.11f) * m);
            }
        }

        /// <summary>Raycast that skips the owner's own colliders.</summary>
        protected bool HitScan(Vector3 from, Vector3 dir, float range, out RaycastHit hit)
        {
            return Gunnery.Cast(from, dir, range, body, out hit);
        }
    }
}
