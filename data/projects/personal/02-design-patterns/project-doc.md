# 我代码里真正用到的设计模式

不是 GoF 23 种的目录，只看我这几年的代码里**实际出现**的，以及哪些是主动设计的、哪些是事后才认出来的。

> 只写能在代码里找到证据的。没写进这份文档的，就是我没有实际用过，或者用了但没到"能讲清取舍"的程度。

---

## 一、依赖倒置 + 抽象接口（Dependency Inversion）

### 代码位置

`xuanyu/include/IHardware.h`

```cpp
class IHardware {
public:
    virtual ~IHardware() = default;
    virtual int Open() = 0;
    virtual void Close() = 0;
    virtual int SM3_Hash(const unsigned char* data, int len, unsigned char* out) = 0;
    virtual int SM2_Sign(uint8_t slot, const std::vector<uint8_t>& data,
                         std::vector<uint8_t>& outSig) = 0;
    virtual int SM2_KeyExchange(...) = 0;
};
```

`xuanyu/src/AuthClient.cpp:50`

```cpp
AuthClient::AuthClient(IHardware* hw) : ctx_(std::make_unique<Context>()) {
    if (hw) {
        hw_.reset(hw);                    // 外部注入
    } else {
        hw_.reset(new HardwareAdapter()); // 默认实现
    }
}
```

### 当时的动机

国密通信要支持两套后端：

| 后端 | 场景 |
|---|---|
| 软件实现（gmssl） | 没有硬件时开发、跑测试 |
| 大唐加密芯片 | 正式部署 |

第一版是一个类里 `if (use_hardware)` 判断。问题是：**没有芯片就没法测**，整条认证链路在开发机上跑不起来。

抽了 `IHardware` 之后，`AuthClient` 只认接口。测试时塞一个 mock 实现进去，业务逻辑不用改。

### 为什么这么设计

- 上层 `AuthClient` 不应该知道密钥是在芯片里还是在内存里
- 两套后端的接口签名差异（SDK 用 `unsigned char*` 出参、业务用 `std::vector<uint8_t>&`）全部收敛在 `HardwareAdapter` 内部
- 换后端 = 换构造参数，不动业务代码

### Interview note

> The reason I introduced `IHardware` wasn't "design patterns say so". It was that I couldn't test the authentication flow without the chip. Abstracting the interface let me plug in a software backend and run the full chain on a dev machine.
>
> The constructor takes the interface pointer — if you pass `nullptr` it falls back to the hardware implementation. So production code doesn't change, but tests can inject a mock.

---

## 二、适配器（Adapter）

### 代码位置

`xuanyu/include/HardwareAdapter.h` / `src/HardwareAdapter.cpp`

```cpp
class HardwareAdapter : public IHardware {
public:
    int SM2_Sign(uint8_t slot, const std::vector<uint8_t>& data,
                 std::vector<uint8_t>& outSig) override {
        // vector -> 裸指针；SDK 错误码 -> 统一返回值
        unsigned char sigbuf[64] = {0};
        int rc = HardwareAdapter_SM2_Sign_Digest(h_, slot, digest, &sigptr, &siglen);
        if (rc != 0) return rc;
        outSig.assign(sigbuf, sigbuf + 64);
        return 0;
    }
};
```

### 当时的动机

第三方芯片 SDK 是 C 接口：

```c
int HardwareAdapter_SM2_Sign(HardwareAdapter_C* h,
                             uint8_t slot,
                             const unsigned char* data, size_t data_len,
                             unsigned char** outSig, size_t* out_len);
```

业务代码希望用 `std::vector<uint8_t>`。`HardwareAdapter` 夹在中间负责三件事：

1. **内存管理**：SDK 返回的 `unsigned char*` 谁来释放（SDK 内部管理，适配层只做拷贝）
2. **类型转换**：`vector` ↔ 裸指针
3. **错误码统一**：SDK 的 `0x...` 返回码转成 `IHardware` 约定的返回值

### 为什么不用 Bridge

Bridge 适用于「抽象和实现**都有两个维度**独立变化」。这里的维度只有一个（后端是谁），不需要拆成两棵树。用 Bridge 是过度设计。

### Interview note

> The chip vendor's SDK is a C API with raw pointers and its own error codes. The adapter's job is narrow: convert `std::vector` to pointers, copy results back, normalize return codes. I deliberately didn't use Bridge here — there's only one axis of variation (which backend), so an extra layer of indirection would just be noise.

---

## 三、模板方法 + 泛型仓储（Template Method / Generic Repository）

### 代码位置

`BaoSteelCode/MyOrm/BLL/DAL/BaseDAL.cs`

```csharp
public class BaseDAL<Tentity> where Tentity : Entity
{
    protected DbContext _Dbcontext;

    public virtual int Add(Tentity entity)          { return _Dbcontext.InsertWithInt32Identity(entity); }
    public virtual int Update(Tentity entity)       { return _Dbcontext.Update<Tentity>(entity); }
    public virtual int Delete(Tentity entity)       { return _Dbcontext.Delete<Tentity>(entity); }
    public virtual List<Tentity> ToList()           { return _Dbcontext.GetTable<Tentity>().ToList(); }

    public virtual Tentity SingleOrDefaultWithCondition(Func<Tentity,bool> func) { ... }
    public virtual List<Tentity> ToListWithCondition(Func<Tentity,bool> Condition) { ... }
    // 共 12 个 virtual 方法
}
```

### 当时的动机

二十多张业务表，每张表原本有 Model / BLL / View 三套硬编码。表结构一改，三处都要动。

`BaseDAL<T>` 把增删改查统一掉，具体的 DAL 继承它，只在需要特殊逻辑时覆盖某个方法（这就是 `virtual` 的意义）。

### 准确的说法

严格讲这是 **泛型仓储（Generic Repository）+ 模板方法**的混合。

只说「模板方法」会误导——模板方法强调的是「骨架在父类、步骤在子类」，而这里的重点其实是**泛型消除了重复代码**。

**面试时说「泛型仓储」比说「模板方法」更准确。**

### Interview note

> I wouldn't call this purely Template Method. The main win was generics — twenty tables each had three hardcoded layers, and a schema change meant editing three places. After `BaseDAL<T>`, adding a table became one definition.
>
> The `virtual` methods matter for the exception cases: some tables need custom delete semantics (soft delete), so they override just that method instead of rewriting the whole class.

---

## 四、元数据驱动（Attribute + Reflection）

### 代码位置

**定义特性**：`BaoSteelCode/MyOrm/Linq2Oracle/Attributes/`

```csharp
[AttributeUsage(AttributeTargets.Class)]
public class TableAttribute : Attribute { public string Name { get; set; } }

[AttributeUsage(AttributeTargets.Property)]
public class ColumnAttribute : Attribute { public string Name { get; set; } }
```

`BaoSteelCode/.../Framework.XCOM/Common/SocketFieldAttribute.cs`

```csharp
public class SocketFieldAttribute : Attribute {
    public SocketFieldAttribute(int from, int length) { From = from; Length = length; }
    public int From { get; set; }      // 报文中的字节偏移
    public int Length { get; set; }    // 字段长度
}
```

**消费特性**：`Framework.XCOM/Common/MessageUtil.cs:56`

```csharp
foreach (PropertyInfo propertyInfo in properties)
{
    var customerAttributes = propertyInfo.GetCustomAttributes(true);
    foreach (var attribute in customerAttributes)
    {
        if (attribute is SocketFieldAttribute attr)
        {
            var str = message.Buffer.GetStr(attr.From, attr.Length);
            if (propertyInfo.PropertyType == typeof(Int32))
                propertyInfo.SetValue(t, Convert.ToInt32(str));
            else if (propertyInfo.PropertyType == typeof(Decimal))
                propertyInfo.SetValue(t, Convert.ToDecimal(str));
            // ...
        }
    }
}
```

### 当时的动机

钢厂 L2 层和 L3 之间是**定长报文协议**，每个字段有固定的偏移和长度。

第一版的写法是：

```csharp
// 每加一个字段，就要改三处：字段定义、打包、解包
short msgId = BitConverter.ToInt16(buf, 4);
string appName = Encoding.ASCII.GetString(buf, 6, 16);
```

协议一改，打包和解包两处都要同步改，很容易漏。

改成特性标注之后：

```csharp
public class ProductionMessage : XcomModel
{
    [SocketField(4, 2)]  public short MsgId { get; set; }
    [SocketField(6, 16)] public string AppName { get; set; }
    [SocketField(22, 4)] public int NodeId { get; set; }
}
```

解析器用反射读特性、按偏移取字节写入属性。**协议变更只改特性参数，不动解析代码。**

### 这个不算 GoF 模式

GoF 23 种里没有「元数据驱动」。但它是企业开发里最常见的抽象手法之一：

| 语言 | 等价物 |
|---|---|
| Java | 注解 + 反射 |
| C# | Attribute + Reflection |
| C++ | `#pragma pack` + `offsetof` 宏 |
| Python | 装饰器 + `__annotations__` |

写在这里是因为：它解决的问题（消除重复的解析代码）和设计模式要解决的问题是同一类。

### Interview note

> This one isn't in the GoF book, but it's the same idea — move the variable part into metadata, let a generic routine read it. The protocol fields' offsets became attribute arguments, and the parser became a single reflection loop.

---

## 五、工厂方法（Factory Method）—— 轻量使用

### 代码位置

`DKKJ/rtk-gnss-worker/src/config.py:17,37,98`

```python
class Config:
    @classmethod
    def from_file(cls, file_path: str) -> 'Config':
        """从文件加载配置"""

    @classmethod
    def from_env(cls, prefix: str = 'GNSS_') -> 'Config':
        """从环境变量加载配置"""

    @classmethod
    def default(cls) -> 'Config':
        """默认配置"""
```

### 说明

这是类方法形式的工厂，让「如何构造 Config」与「Config 怎么用」分开。调用方不需要知道配置从哪里来——测试时可以 `Config.default()`，生产时 `Config.from_env()`。

属于轻量用法，不必在面试里当重点讲。但它说明一个习惯：**构造逻辑进工厂，不散落在调用方。**

### Interview note

> Light usage — class methods as factory. The point is that callers don't care whether config came from a file, env vars, or defaults. It made testing easier: `Config.default()` in tests, `Config.from_env()` in production.

---

## 六、一个设计文档和代码不一致的地方（值得讲）

### 情况

`DKKJ/rtk-gnss-worker/docs/04-interface-specification.md` 设计的是标准策略模式：

```python
class LocationPublisher(Protocol):
    async def initialize(self) -> bool: ...
    async def publish(self, location: LocationData) -> bool: ...

class FilePublisher(LocationPublisher): ...
class CallbackPublisher(LocationPublisher): ...
class SocketPublisher(LocationPublisher): ...
class MQTTPublisher(LocationPublisher): ...
```

但 `src/location_publisher.py:31` 的实际实现是：

```python
def publish(self, location) -> bool:
    if self.output_type == 'file':
        return self._publish_to_file(location)
    elif self.output_type == 'callback':
        return self._publish_to_callback(location)
    else:
        self.logger.warning(f"Unknown output type: {self.output_type}")
        return False
```

**一个类 + 类型判断分支**。不是策略模式。

### 为什么会这样

- 项目初期只有 file 和 callback 两种输出，写 if/elif 更快
- 设计文档是在做接口规范时写的，那时候规划了 4 种发布器
- 实际只实现了 2 种，就没按文档重构

### 这个差异本身说明什么

1. **设计文档不等于代码**。写文档时容易规划得比实际需要多
2. **2~3 个分支用 if/elif 是合理的**。等到真要加第 4 种（MQTT），再抽接口也不迟
3. 但如果当时就有测试需求（比如想 mock 发布器），抽象就该提前做

### Interview note

> I designed this as a Strategy pattern in the spec — a `LocationPublisher` protocol with four implementations. The actual code ended up as a single class with if/elif branches, because we only shipped two output types.
>
> I think that was the right call at the time: two branches don't justify an abstraction. But it does mean the doc is ahead of the code. If a third output type comes in, that's when I'd refactor to the protocol.
>
> The honest version: I wrote the spec thinking about extensibility, then shipped the simplest thing that worked, and never went back to reconcile them.

---

## 七、我没用过的

被问到「还知道哪些模式」时，如实说：

| 模式 | 为什么没用过 |
|---|---|
| **Observer** | 没有「一个事件多个订阅者」的需求。rtk-gnss-worker 里的 `location_callback` 是**单个** `Callable` 字段，不是观察者 |
| **Visitor** | 没做过编译器 AST 遍历、没做过复杂文档结构 |
| **Chain of Responsibility** | 没做过中间件/过滤器链 |
| **Builder** | 没遇到参数超过 10 个、需要流式构造的对象 |
| **Singleton** | 用框架自带的（如 logger），没有自己实现过 |
| **Proxy** | 没做过远程代理或懒加载代理 |
| **Composite** | 没做过树形结构的统一处理 |

### 关于 `location_callback`

代码是：

```python
self.location_callback: Optional[Callable[[LocationData], None]] = None

def set_location_callback(self, callback):
    self.location_callback = callback
```

单个回调字段，赋值替换。**不是观察者**——观察者要有订阅者列表、注册/注销、多播。这里连"多个订阅者"都不支持。

面试被问"你用过观察者吗"，如果拿这个回答，会被追问"那多个订阅者怎么处理"，然后就没话说了。

---

## 八、一个命名误导的坑

### 情况

`BaoSteelCode/NingBoSteel/KR_L2/BLL/Factory.cs`

```csharp
public class Factory
{
    private const string SELECT_SQL = "select factory_id,factory_name from t_wh_factory";
    private const string SELECT_FACTORY_NAME = "select factory_name from t_wh_factory where factory_id=:factory_id";

    public DataTable QueryResult() { ... }
    public string GetFactoryName(string id) { ... }
}
```

### 问题

这个类叫 `Factory`，但它是**查询「工厂」这张业务表**的 DAL/业务类，跟**工厂模式毫无关系**。

`t_wh_factory` 里的 factory 是「工厂」的意思（钢厂），不是「工厂模式」的 factory。

### 教训

命名要能说清「它解决什么问题」。`Factory` 这个名字：

- 让人以为是创建型模式
- 实际上是个查询类
- 真正的语义应该是 `SteelFactoryRepository` 或 `FactoryInfoService`

这个坑说明：**同一个英文词在不同语境下有不同含义**，命名时要想清楚读者会怎么理解。

### Interview note

> Small but real story: I have a class called `Factory` in an old steel-plant project. It has nothing to do with the Factory pattern — it queries a table called `t_wh_factory`, where "factory" means a steel mill. It confused people for years. The lesson is naming should describe what the thing does, not reuse a term that already means something else in another context.

---

## 九、总结：我理解的「会用设计模式」

不是记住 23 种定义，是**能判断什么时候该加一层、什么时候不该加**。

我自己的三条判断标准：

1. **有测试需求时优先抽象**。`IHardware` 是因为不抽象就没法测，不是为了"设计而设计"。
2. **变化点有 3 个以上才抽象**。`LocationPublisher` 只有 2 种就用 if/elif；如果一开始规划了 4 种却没实现，文档和代码就会分裂。
3. **抽象名字要能说清它在解决什么**。`HardwareAdapter` 一眼能懂；`Factory.cs` 那个查工厂表的类叫 Factory，反而误导。

### 我在代码里实际写过的完整清单

| 模式 | 位置 | 主动性 |
|---|---|---|
| 依赖倒置（接口 + 注入） | `xuanyu` 的 `IHardware` | 主动设计 |
| 适配器 | `xuanyu` 的 `HardwareAdapter` | 主动设计 |
| 模板方法 + 泛型仓储 | `MyOrm` 的 `BaseDAL<T>` | 主动设计 |
| 元数据驱动 | `Linq2Oracle/Attributes`、`SocketFieldAttribute` | 主动设计 |
| 工厂方法（轻量） | `rtk-gnss-worker` 的 `Config.from_*` | 顺手的习惯 |

**就这 5 个。** 没有更多。
