using UnityEngine;

namespace RobotArena
{
    // ======================================================================
    // WARDEN: carries a slab shield on its left arm. Shots that land on the
    // shield wear the shield down instead of the robot. The shield breaks if it
    // takes too much, then is patched up again after a while. BRACE rebuilds it
    // at once and throws an energy wall across the whole front for a few seconds.
    // ======================================================================
    public class ShieldBrace : Superpower
    {
        public const float ShieldMax = 1500f;
        const float Bleed = 0.08f;          // share of a blocked hit that still gets through
        const float RegenDelay = 4f;        // seconds without a hit before the shield starts to mend
        const float RegenRate = 90f;        // shield points a second while mending
        const float BrokenTime = 14f;       // a broken shield is out of the fight this long
        static readonly Color WallColor = new Color(1f, 0.72f, 0.3f);

        Transform shield;
        Bounds shieldBounds;
        float shieldHp = ShieldMax;
        float lastHit = -99f;
        float brokenUntil;
        bool broken;
        float nextSpark, nextSmoke;
        EnergyShell wall;
        // The two hinged wings: folded over the shield's face while walking, swung out to
        // the sides when bracing (they're built open, swept back, in the model).
        Transform wingL, wingR;
        Quaternion wingLRest, wingRRest;
        float open01;
        const float FoldAngle = 202f;   // 180 + the 22 degree sweep the model is built with

        /// <summary>For the HUD: 0..1, or 0 while broken.</summary>
        public float Shield01 => broken ? 0f : shieldHp / ShieldMax;

        protected override void Awake()
        {
            base.Awake();
            title = "BRACE"; button = "BRACE"; cooldown = 22f; duration = 6f;
        }

        protected override void Start()
        {
            base.Start();
            foreach (var t in GetComponentsInChildren<Transform>())
            {
                if (t.name == "Shield" && t.GetComponent<MeshFilter>() != null && shield == null) shield = t;
                else if (t.name == "ShieldWingL" && wingL == null) { wingL = t; wingLRest = t.localRotation; }
                else if (t.name == "ShieldWingR" && wingR == null) { wingR = t; wingRRest = t.localRotation; }
            }
            PoseWings(0f);
            if (shield != null)
            {
                shieldBounds = shield.GetComponent<MeshFilter>().sharedMesh.bounds;
                // Shots that graze the rim or hit the hull just behind it still count.
                shieldBounds.Expand(new Vector3(0.6f, 0.6f, 0.9f) * Mathf.Max(0.5f, Size / 2.5f));
            }
            if (self != null) self.Absorb = Guard;
        }

        protected override void Update()
        {
            base.Update();
            if (self == null || self.IsDead) return;
            // Wings swing out fast when bracing and fold back slower afterwards.
            float want = Active && !broken ? 1f : 0f;
            float was = open01;
            open01 = Mathf.MoveTowards(open01, want, Time.deltaTime * (want > open01 ? 2.6f : 1.2f));
            if (open01 != was)
            {
                PoseWings(open01);
                if (was == 0f || open01 == 1f) GameAudio.Play(was == 0f ? Sfx.ShieldOpen : Sfx.ShieldLocked, shield != null ? shield.position : transform.position);
            }
            if (broken)
            {
                if (Time.time >= brokenUntil) Restore(0.6f);
                else if (shield != null && Time.time >= nextSmoke)
                {
                    nextSmoke = Time.time + 0.35f;
                    Fx.Sparks(shield.position, shield.forward, 6, 9f, 80f);
                }
            }
            else if (Time.time - lastHit > RegenDelay && shieldHp < ShieldMax)
                shieldHp = Mathf.Min(ShieldMax, shieldHp + RegenRate * Time.deltaTime);
        }

        float Guard(float amount, Vector3 point)
        {
            // While braced, everything from the front stops on the energy wall.
            if (Active && FromFront(point))
            {
                if (wall != null) wall.Flare(0.8f);
                Spark(point, WallColor);
                return amount * Bleed;
            }
            if (broken || shield == null || !OnShield(point)) return amount;

            lastHit = Time.time;
            shieldHp -= amount;
            Spark(point, new Color(1f, 0.85f, 0.6f));
            if (shieldHp > 0f) return amount * Bleed;

            // The shield gives way: what it couldn't hold goes through.
            float through = -shieldHp;
            Break();
            return amount * Bleed + through;
        }

        bool OnShield(Vector3 point)
        {
            Vector3 p = shield.InverseTransformPoint(point);
            if (shieldBounds.Contains(p)) return true;
            // Open wings widen the shield to the sides.
            if (open01 > 0.8f)
            {
                var wide = shieldBounds;
                wide.Expand(new Vector3(shieldBounds.size.x * 1.9f, 0f, 0.6f));
                return wide.Contains(p);
            }
            return false;
        }

        /// <summary>0 = wings folded over the face, 1 = open to the sides.</summary>
        void PoseWings(float t)
        {
            float e = t * t * (3f - 2f * t);
            float fold = FoldAngle * (1f - e);
            // Right wing swings forward (towards +z) as it folds, the left one mirrors it.
            if (wingR != null) wingR.localRotation = wingRRest * Quaternion.Euler(0f, -fold, 0f);
            if (wingL != null) wingL.localRotation = wingLRest * Quaternion.Euler(0f, fold, 0f);
        }

        bool FromFront(Vector3 point)
        {
            Transform aim = turret != null && turret.yawPivot != null ? turret.yawPivot : transform;
            Vector3 to = Flat(point - transform.TransformPoint(HullCenter));
            return Vector3.Dot(to.normalized, Flat(aim.forward).normalized) > 0.2f;
        }

        void Spark(Vector3 point, Color color)
        {
            if (Time.time < nextSpark) return;
            nextSpark = Time.time + 0.07f;
            Fx.Sparks(point, (point - self.Center).normalized, 12, 16f, 70f);
            Fx.EnergyBurst(point, color, 0.4f);
        }

        void Break()
        {
            broken = true;
            shieldHp = 0f;
            brokenUntil = Time.time + BrokenTime;
            if (shield != null)
            {
                Fx.SmallBlast(shield.position, 1.4f * Size / 2.5f);
                Fx.Sparks(shield.position, shield.forward, 40, 22f, 90f);
            }
            GameAudio.Play(Sfx.ShieldBreak, transform.position, 1f, 0.7f);
        }

        void Restore(float fraction)
        {
            if (broken && shield != null) Fx.EnergyBurst(shield.position, WallColor, 1.2f);
            broken = false;
            shieldHp = Mathf.Max(shieldHp, ShieldMax * fraction);
        }

        protected override void Begin()
        {
            Restore(1f);
            shieldHp = ShieldMax;
            Transform aim = turret != null && turret.yawPivot != null ? turret.yawPivot : transform;
            Vector3 ext = HullExtents, c = HullCenter;
            Vector3 baseLocal = aim.InverseTransformPoint(transform.TransformPoint(new Vector3(0f, c.y - ext.y, 0f)));
            wall = PowerFx.Wall(aim, baseLocal, 130f, Mathf.Max(ext.x, ext.z) * 1.2f, ext.y * 2.4f, WallColor);
            GameAudio.Play(Sfx.ShieldBraceCharge, transform.position, 0.9f, 0.55f);
        }

        protected override void End()
        {
            if (wall != null) wall.Dismiss();
            wall = null;
        }

        public override bool AiWants(Damageable target, float dist)
        {
            if (target == null || dist > 180f) return false;
            if (!broken && shieldHp > ShieldMax * 0.35f && HealthFraction > 0.6f) return false;
            return Vector3.Angle(Flat(transform.forward), Flat(target.Center - transform.position)) < 60f;
        }

        void OnDestroy()
        {
            if (self != null && self.Absorb == Guard) self.Absorb = null;
        }
    }
}
