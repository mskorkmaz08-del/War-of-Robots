using System.Collections;
using UnityEngine;

namespace RobotArena
{
    /// <summary>
    /// A shell in flight. It flies by itself (no physics body): every frame it moves along its
    /// arc, falling with gravity, and checks what it passes through, so a hit lands exactly
    /// where the shell meets the armour. A direct hit does its full damage through the armour
    /// (front plates resist, the back is thin, glancing hits bounce off and fly on); the blast
    /// around it only does a share. Artillery shells (no direct damage) just explode.
    /// </summary>
    public class Shell : MonoBehaviour
    {
        public Damageable owner;
        public float damage = 120f;
        public float radius = 7f;
        public float force = 9f;
        public float fxSize = 1.2f;
        /// <summary>Direct hits do full damage through the armour; the blast does <see cref="splash"/> of it.</summary>
        public bool direct;
        public float splash = 1f;
        /// <summary>Velocity now (m/s).</summary>
        public Vector3 velocity;
        public float life = 6f;
        bool exploded;
        bool bounced;
        float age;
        Rigidbody ownerBody;

        /// <summary>Layer of shells and missiles (TransparentFX): set not to collide with Ignore Raycast walls.</summary>
        public const int ShotLayer = 1;

        // Shells are reused: making and destroying a sphere with a trail for every round
        // fired cost phones a hitch in long fights.
        static readonly System.Collections.Generic.Stack<Shell> pool = new System.Collections.Generic.Stack<Shell>();
        TrailRenderer trail;
        Renderer body;

        public static Shell Spawn(Vector3 pos, Vector3 velocity, Damageable owner, Color glow, float size = 0.7f)
        {
            var assets = GameAssets.Get();
            Shell shell = null;
            while (pool.Count > 0 && shell == null) shell = pool.Pop();
            if (shell == null)
            {
                var go = GameObject.CreatePrimitive(PrimitiveType.Sphere);
                go.name = "Shell";
                go.layer = ShotLayer;
                Destroy(go.GetComponent<Collider>());
                shell = go.AddComponent<Shell>();
                shell.body = go.GetComponent<Renderer>();
                shell.body.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
            }
            else
            {
                // Back to a fresh shell's settings (callers set what they need after Spawn).
                shell.damage = 120f; shell.radius = 7f; shell.force = 9f; shell.fxSize = 1.2f;
                shell.direct = false; shell.splash = 1f; shell.life = 6f;
                shell.exploded = false; shell.bounced = false; shell.age = 0f;
            }
            var t = shell.transform;
            t.position = pos;
            t.localScale = Vector3.one * size;
            if (assets != null) shell.body.sharedMaterial = assets.Glow(glow, 3f);
            shell.trail = AddTrail(shell.gameObject, glow, size * 1.2f, 0.25f);
            shell.owner = owner;
            shell.ownerBody = owner != null ? owner.Body : null;
            shell.velocity = velocity;
            if (!shell.gameObject.activeSelf) shell.gameObject.SetActive(true);
            shell.trail.Clear();
            return shell;
        }

        /// <summary>Done with this shell: back to the pool (unless something else rides on it, like a cluster canister).</summary>
        void Release()
        {
            if (TryGetComponent<ClusterCanister>(out _) || pool.Count >= 64) { Destroy(gameObject); return; }
            owner = null;
            ownerBody = null;
            gameObject.SetActive(false);
            pool.Push(this);
        }

        void Update()
        {
            if (exploded) return;
            float dt = Time.deltaTime;
            if (dt <= 0f) return;
            age += dt;
            Vector3 p = transform.position;
            if (age > life || p.y < -60f) { Explode(p, null); return; }
            Vector3 nv = velocity + Physics.gravity * dt;
            Vector3 step = (velocity + nv) * 0.5f * dt;
            float len = step.magnitude;
            if (len > 0.0001f && Gunnery.Cast(p, step / len, len, ownerBody, out RaycastHit hit))
            {
                Impact(hit, step / len);
                return;
            }
            transform.position = p + step;
            velocity = nv;
        }

        void Impact(RaycastHit hit, Vector3 dir)
        {
            var d = hit.collider.GetComponentInParent<Damageable>();
            bool enemy = d != null && !d.IsDead && (owner == null || d.team != owner.team);
            if (direct && !bounced && enemy)
            {
                var r = Gunnery.Hit(owner, d, hit, dir, damage, Gunnery.Kind.Kinetic, damage >= 100f);
                if (r.ricochet)
                {
                    // Glanced off: it skips away with most of its speed and goes off wherever it lands.
                    bounced = true;
                    Vector3 v = Vector3.Reflect(velocity, hit.normal) * 0.65f;
                    velocity = v;
                    transform.position = hit.point + hit.normal * 0.4f;
                    Fx.Sparks(hit.point, v.normalized, 26, 30f, 40f);
                    Fx.Flash(hit.point, new Color(1f, 0.85f, 0.5f), 10f, 2f, 0.08f);
                    GameAudio.Play(Sfx.Ricochet, hit.point, 1f, Random.Range(1.5f, 1.8f));
                    if (d.Body != null && !d.Body.isKinematic)
                        d.Body.AddForceAtPosition(dir * 0.05f * Explosions.RobotPush(d.Body), Vector3.Lerp(hit.point, d.Body.worldCenterOfMass, 0.6f), ForceMode.VelocityChange);
                    return;
                }
                Fx.Sparks(hit.point, hit.normal, 18, 22f, 70f);
                GameAudio.Play(r.mult < 0.9f ? Sfx.ShellHitArmour : Sfx.ShellPenetrate, hit.point);
                if (d.Body != null && !d.Body.isKinematic)
                    d.Body.AddForceAtPosition(dir * Mathf.Min(0.4f, damage / 1500f) * Explosions.RobotPush(d.Body), Vector3.Lerp(hit.point, d.Body.worldCenterOfMass, 0.6f), ForceMode.VelocityChange);
                Explode(hit.point, d);
                return;
            }
            if (!enemy && hit.rigidbody != null && !hit.rigidbody.isKinematic)
                hit.rigidbody.AddForceAtPosition(velocity.normalized * Mathf.Min(4f, 2000f / hit.rigidbody.mass), hit.point, ForceMode.VelocityChange);
            Explode(hit.point + hit.normal * 0.3f, null);
        }

        void Explode(Vector3 p, Damageable directlyHit)
        {
            if (exploded) return;
            exploded = true;
            // After a direct hit or a bounce only the blast's share goes round.
            float blast = direct ? damage * splash : damage;
            Explosions.Detonate(p, radius, blast, force, owner, fxSize, directlyHit);
            Release();
        }

        public static void IgnoreOwner(Collider c, Damageable owner)
        {
            if (c == null || owner == null) return;
            foreach (var oc in owner.GetComponentsInChildren<Collider>())
                Physics.IgnoreCollision(c, oc, true);
        }

        public static TrailRenderer AddTrail(GameObject go, Color color, float width, float time)
        {
            var assets = GameAssets.Get();
            // A reused shell already has its trail: set it up again.
            if (!go.TryGetComponent<TrailRenderer>(out var trail)) trail = go.AddComponent<TrailRenderer>();
            trail.time = time;
            trail.startWidth = width;
            trail.endWidth = 0f;
            trail.minVertexDistance = 0.5f;
            trail.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
            if (assets != null) trail.sharedMaterial = assets.ParticleAdditive();
            var g = new Gradient();
            g.SetKeys(
                new[] { new GradientColorKey(Color.white, 0f), new GradientColorKey(color, 0.3f), new GradientColorKey(color, 1f) },
                new[] { new GradientAlphaKey(1f, 0f), new GradientAlphaKey(0f, 1f) });
            trail.colorGradient = g;
            return trail;
        }
    }

    /// <summary>Homing missile: pops out of the pod, then curves onto its target.</summary>
    public class Missile : MonoBehaviour
    {
        public Damageable owner;
        public Damageable target;
        public float damage = 55f;
        public float radius = 8f;
        public float speed = 70f;
        public float turnRate = 140f;
        public float launchTime = 0.4f;
        /// <summary>With no target, fly to this point (where the player aimed).</summary>
        public Vector3? aimPoint;
        /// <summary>
        /// Heavy warhead (Hellfire): a hit on a robot goes through its armour like a shell (the
        /// thin roof takes more, the front plates less) and only the bystanders get the blast.
        /// </summary>
        public bool armourHit;
        /// <summary>Share of the damage the blast does to robots around a direct armour hit.</summary>
        public const float ArmourHitSplash = 0.5f;

        Rigidbody rb;
        ParticleSystem smoke;
        ParticleSystem flame;
        float age;
        bool exploded;
        Vector3 wobbleSeed;

        public static Missile Spawn(Vector3 pos, Vector3 launchDir, Damageable owner, Damageable target)
        {
            var assets = GameAssets.Get();
            var go = new GameObject("Missile");
            go.transform.SetPositionAndRotation(pos, Quaternion.LookRotation(launchDir));

            var bodyMesh = GameObject.CreatePrimitive(PrimitiveType.Capsule);
            bodyMesh.transform.SetParent(go.transform, false);
            bodyMesh.transform.localRotation = Quaternion.Euler(90f, 0f, 0f);
            bodyMesh.transform.localScale = new Vector3(0.45f, 0.9f, 0.45f);
            Destroy(bodyMesh.GetComponent<Collider>());
            if (assets != null) bodyMesh.GetComponent<Renderer>().sharedMaterial = assets.Paint(new Color(0.85f, 0.85f, 0.8f), 0.4f, 0.5f, false);

            var tip = GameObject.CreatePrimitive(PrimitiveType.Sphere);
            tip.transform.SetParent(go.transform, false);
            tip.transform.localPosition = new Vector3(0f, 0f, 0.9f);
            tip.transform.localScale = Vector3.one * 0.42f;
            Destroy(tip.GetComponent<Collider>());
            if (assets != null) tip.GetComponent<Renderer>().sharedMaterial = assets.Glow(new Color(1f, 0.2f, 0.1f), 2f);

            var col = go.AddComponent<SphereCollider>();
            col.radius = 0.5f;
            go.layer = Shell.ShotLayer;

            var m = go.AddComponent<Missile>();
            m.owner = owner;
            m.target = target;
            m.rb = go.AddComponent<Rigidbody>();
            m.rb.mass = 40f;
            m.rb.useGravity = false;
            m.rb.interpolation = RigidbodyInterpolation.Interpolate;
            m.rb.collisionDetectionMode = CollisionDetectionMode.ContinuousDynamic;
            Compat.SetVelocity(m.rb, launchDir * 22f + (owner != null && owner.Body != null ? Compat.GetVelocity(owner.Body) : Vector3.zero));
            Shell.IgnoreOwner(col, owner);

            var tail = new GameObject("Tail").transform;
            tail.SetParent(go.transform, false);
            tail.localPosition = new Vector3(0f, 0f, -1f);
            tail.localRotation = Quaternion.LookRotation(Vector3.back);
            m.smoke = Fx.SmokeTrail(tail, 0.9f, new Color(0.75f, 0.75f, 0.75f, 0.55f));
            m.flame = Fx.ThrusterFlame(tail, 0.35f, new Color(1f, 0.6f, 0.2f));
            Fx.SetRate(m.flame, 80f);
            m.wobbleSeed = Random.insideUnitSphere * 10f;
            return m;
        }

        void FixedUpdate()
        {
            age += Time.fixedDeltaTime;
            if (age > 7f)
            {
                Explode(transform.position);
                return;
            }
            Vector3 v = Compat.GetVelocity(rb);
            Vector3 dir = v.sqrMagnitude > 0.01f ? v.normalized : transform.forward;

            if (age > launchTime)
            {
                Vector3 desired = dir;
                if (target != null && !target.IsDead)
                {
                    Vector3 tv = target.Body != null ? Compat.GetVelocity(target.Body) : Vector3.zero;
                    float t = Vector3.Distance(transform.position, target.Center) / speed;
                    desired = (target.Center + tv * t * 0.7f - transform.position).normalized;
                }
                else if (aimPoint.HasValue && (aimPoint.Value - transform.position).sqrMagnitude > 9f)
                    desired = (aimPoint.Value - transform.position).normalized;
                // A little wobble so a salvo spreads out like a swarm.
                Vector3 wobble = new Vector3(
                    Mathf.PerlinNoise(wobbleSeed.x, age * 2f) - 0.5f,
                    Mathf.PerlinNoise(wobbleSeed.y, age * 2f) - 0.5f,
                    Mathf.PerlinNoise(wobbleSeed.z, age * 2f) - 0.5f) * 0.25f;
                desired = (desired + wobble).normalized;
                dir = Vector3.RotateTowards(dir, desired, turnRate * Mathf.Deg2Rad * Time.fixedDeltaTime, 0f);
                float currentSpeed = Mathf.MoveTowards(v.magnitude, speed, 90f * Time.fixedDeltaTime);
                Compat.SetVelocity(rb, dir * currentSpeed);
            }
            else
            {
                Compat.SetVelocity(rb, v * 0.97f + Vector3.up * 0.2f);
            }

            rb.MoveRotation(Quaternion.LookRotation(dir));
        }

        void OnCollisionEnter(Collision collision)
        {
            Vector3 p = collision.contactCount > 0 ? collision.GetContact(0).point : transform.position;
            Damageable direct = null;
            if (armourHit && !exploded && collision.collider != null)
            {
                var d = collision.collider.GetComponentInParent<Damageable>();
                if (d != null && !d.IsDead && (owner == null || d.team != owner.team))
                {
                    // Find the exact face it struck: a short ray along its flight onto that collider.
                    Vector3 dir = transform.forward;
                    if (collision.collider.Raycast(new Ray(p - dir * 4f, dir), out RaycastHit hit, 8f))
                    {
                        // A shaped-charge warhead: the face it strikes decides (thin roof, thick
                        // front), not the angle, and it never bounces off (Kind.Energy rules).
                        Gunnery.Hit(owner, d, hit, dir, damage, Gunnery.Kind.Energy, damage >= 100f);
                        direct = d;
                    }
                }
            }
            Explode(p, direct);
        }

        void Explode(Vector3 p, Damageable direct = null)
        {
            if (exploded) return;
            exploded = true;
            Fx.Detach(smoke, 2.5f);
            Fx.Detach(flame, 0.5f);
            Explosions.Detonate(p, radius, direct != null ? damage * ArmourHitSplash : damage, 6f, owner, direct != null ? 1.4f : 1f, direct);
            Destroy(gameObject);
        }
    }

    /// <summary>Short-lived glowing beam drawn with a LineRenderer.</summary>
    public class Beam : MonoBehaviour
    {
        // Lasers fire many beams a second, so finished beams are kept and reused.
        static readonly System.Collections.Generic.Stack<Beam> Free = new System.Collections.Generic.Stack<Beam>();
        static readonly System.Collections.Generic.Dictionary<Color, Gradient> Gradients = new System.Collections.Generic.Dictionary<Color, Gradient>();

        LineRenderer line;
        float life;
        float age;
        float width;

        public static Beam Spawn(Vector3 from, Vector3 to, float width, Color color, float duration)
        {
            Beam b = null;
            while (Free.Count > 0 && b == null) b = Free.Pop();
            if (b == null)
            {
                var go = new GameObject("Beam");
                var newLine = go.AddComponent<LineRenderer>();
                newLine.positionCount = 2;
                newLine.useWorldSpace = true;
                newLine.numCapVertices = 4;
                newLine.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
                newLine.receiveShadows = false;
                var assets = GameAssets.Get();
                if (assets != null) newLine.sharedMaterial = assets.ParticleAdditive();
                b = go.AddComponent<Beam>();
                b.line = newLine;
            }

            if (!Gradients.TryGetValue(color, out var g))
            {
                g = new Gradient();
                g.SetKeys(
                    new[] { new GradientColorKey(Color.white, 0f), new GradientColorKey(color, 0.5f), new GradientColorKey(color, 1f) },
                    new[] { new GradientAlphaKey(1f, 0f), new GradientAlphaKey(1f, 1f) });
                Gradients[color] = g;
            }

            var line = b.line;
            line.SetPosition(0, from);
            line.SetPosition(1, to);
            line.startWidth = width;
            line.endWidth = width * 0.7f;
            line.colorGradient = g;
            b.life = duration;
            b.width = width;
            b.age = 0f;
            b.gameObject.SetActive(true);
            return b;
        }

        void Update()
        {
            age += Time.deltaTime;
            float k = 1f - Mathf.Clamp01(age / life);
            line.startWidth = width * k;
            line.endWidth = width * 0.7f * k;
            if (age >= life)
            {
                gameObject.SetActive(false);
                Free.Push(this);
            }
        }
    }

    /// <summary>Helper to run a coroutine from static code.</summary>
    public class CoroutineHost : MonoBehaviour
    {
        static CoroutineHost instance;

        public static Coroutine Run(IEnumerator routine)
        {
            if (instance == null) instance = new GameObject("Coroutines").AddComponent<CoroutineHost>();
            return instance.StartCoroutine(routine);
        }
    }
}
