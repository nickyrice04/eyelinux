// SPDX-License-Identifier: MIT
// Linux, Vulkan 1.1. Pre-record once per pass. Only inputs and expert choices vary.
#define _POSIX_C_SOURCE 200809L
#include <vulkan/vulkan.h>
#include <time.h>
#include <unistd.h>
#include "reference.h"

#define VK(call) do { VkResult code_ = (call); if (code_ != VK_SUCCESS) { \
    fprintf(stderr, "%s failed (%d)\n", #call, code_); exit(2); } } while (0)

enum { MAX_DISPATCH = 5, REPS = 24, GPU_REPS = 12 };

struct Context {
    VkInstance instance;
    VkDevice device;
    VkQueue queue;
    VkBuffer buffer;
    VkDeviceMemory memory;
    VkDescriptorPool descriptors;
    VkDescriptorSetLayout bindings;
    VkDescriptorSet set;
    VkPipelineLayout layout;
    VkPipeline ops[OPERATIONS], subgroup[OPERATIONS];
    VkCommandPool pool;
    VkFence fence;
    VkQueryPool timestamps;
    double ns_per_tick;
    uint32_t valid_bits;
    uint32_t *d;
    int has_subgroups;
};

static double us(void) {
    struct timespec t;
    if (clock_gettime(CLOCK_MONOTONIC, &t)) fail("clock");
    return t.tv_sec*1e6 + t.tv_nsec/1e3;
}

// The heap size alone overstates how much more memory this process can use.
// This extension only adds physical-device queries. The budget is a snapshot.
static int has_budget(VkPhysicalDevice pd) {
    uint32_t count = 0;
    VK(vkEnumerateDeviceExtensionProperties(pd, NULL, &count, NULL));
    if (!count) return 0;
    VkExtensionProperties *list = calloc(count, sizeof(*list));
    if (!list) fail("extension list");
    VK(vkEnumerateDeviceExtensionProperties(pd, NULL, &count, list));
    int found = 0;
    for (uint32_t i=0; i<count; ++i)
        if (!strcmp(list[i].extensionName, VK_EXT_MEMORY_BUDGET_EXTENSION_NAME)) found = 1;
    free(list);
    return found;
}

static void init(struct Context *ctx, int native, int real) {
    VkApplicationInfo app = {.sType=VK_STRUCTURE_TYPE_APPLICATION_INFO, .apiVersion=VK_API_VERSION_1_1};
    VkInstanceCreateInfo ici = {.sType=VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO, .pApplicationInfo=&app};
    VK(vkCreateInstance(&ici, NULL, &ctx->instance));
    VkPhysicalDevice list[32], pd = VK_NULL_HANDLE;
    uint32_t n = 32;
    VK(vkEnumeratePhysicalDevices(ctx->instance, &n, list));
    for (uint32_t i=0; i<n; ++i) {
        VkPhysicalDeviceProperties p;
        vkGetPhysicalDeviceProperties(list[i], &p);
        if (native ? (p.deviceType == VK_PHYSICAL_DEVICE_TYPE_INTEGRATED_GPU &&
                      strstr(p.deviceName, "Apple") != NULL)
                   : p.deviceType == VK_PHYSICAL_DEVICE_TYPE_CPU) {
            if (pd != VK_NULL_HANDLE) fail("multiple matching devices");
            pd = list[i];
        }
    }
    if (!pd) fail(native ? "no integrated Apple Vulkan device" : "no software Vulkan device");
    VkPhysicalDeviceMaintenance3Properties m3 = {
        .sType=VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_MAINTENANCE_3_PROPERTIES};
    VkPhysicalDeviceSubgroupProperties sg = {.sType=VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_SUBGROUP_PROPERTIES,
        .pNext=&m3};
    VkPhysicalDeviceProperties2 p = {.sType=VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_PROPERTIES_2, .pNext=&sg};
    vkGetPhysicalDeviceProperties2(pd, &p);
    if (p.properties.apiVersion < VK_API_VERSION_1_1 ||
            p.properties.limits.maxStorageBufferRange < WORDS*4)
        fail("need Vulkan 1.1 and storage for the replay");
    VkSubgroupFeatureFlags flags = VK_SUBGROUP_FEATURE_BASIC_BIT | VK_SUBGROUP_FEATURE_ARITHMETIC_BIT;
    ctx->has_subgroups = (sg.supportedStages & VK_SHADER_STAGE_COMPUTE_BIT) &&
                         (sg.supportedOperations & flags) == flags;
    uint32_t family = UINT32_MAX;
    VkQueueFamilyProperties families[32];
    n = 32;
    vkGetPhysicalDeviceQueueFamilyProperties(pd, &n, families);
    for (uint32_t i=0; i<n; ++i)
        if (families[i].queueFlags & VK_QUEUE_COMPUTE_BIT) { family = i; break; }
    if (family == UINT32_MAX) fail("need compute queue");
    float priority = 1.f;
    VkDeviceQueueCreateInfo queue = {.sType=VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO,
        .queueFamilyIndex=family, .queueCount=1, .pQueuePriorities=&priority};
    VkDeviceCreateInfo dci = {.sType=VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO,
        .queueCreateInfoCount=1, .pQueueCreateInfos=&queue};
    VK(vkCreateDevice(pd, &dci, NULL, &ctx->device));
    VkDevice dev = ctx->device;
    vkGetDeviceQueue(dev, family, 0, &ctx->queue);
    ctx->valid_bits = families[family].timestampValidBits;
    ctx->ns_per_tick = p.properties.limits.timestampPeriod;
    if (ctx->valid_bits && ctx->valid_bits <= 64 &&
            isfinite(ctx->ns_per_tick) && ctx->ns_per_tick > 0) {
        VkQueryPoolCreateInfo queries = {.sType=VK_STRUCTURE_TYPE_QUERY_POOL_CREATE_INFO,
            .queryType=VK_QUERY_TYPE_TIMESTAMP, .queryCount=2*MAX_DISPATCH};
        VK(vkCreateQueryPool(dev, &queries, NULL, &ctx->timestamps));
    }
    VkBufferCreateInfo bci = {.sType=VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO,
        .size=WORDS*4, .usage=VK_BUFFER_USAGE_STORAGE_BUFFER_BIT};
    VK(vkCreateBuffer(dev, &bci, NULL, &ctx->buffer));
    VkMemoryRequirements req;
    vkGetBufferMemoryRequirements(dev, ctx->buffer, &req);
    int reported = has_budget(pd);
    VkPhysicalDeviceMemoryBudgetPropertiesEXT budget = {
        .sType=VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_MEMORY_BUDGET_PROPERTIES_EXT};
    VkPhysicalDeviceMemoryProperties2 props = {.sType=VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_MEMORY_PROPERTIES_2,
        .pNext=reported ? &budget : NULL};
    vkGetPhysicalDeviceMemoryProperties2(pd, &props);
    VkPhysicalDeviceMemoryProperties mp = props.memoryProperties;
    VkMemoryPropertyFlags want = VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT | VK_MEMORY_PROPERTY_HOST_COHERENT_BIT;
    uint32_t mt = UINT32_MAX;
    unsigned best = 0;
    for (uint32_t i=0; i<mp.memoryTypeCount; ++i) {
        VkMemoryPropertyFlags f = mp.memoryTypes[i].propertyFlags;
        if (!(req.memoryTypeBits & (1u<<i)) || (f & want) != want) continue;
        unsigned score = 1u + 2u*!!(f & VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT) +
                         !!(f & VK_MEMORY_PROPERTY_HOST_CACHED_BIT);
        if (score > best) { best = score; mt = i; }
    }
    if (mt == UINT32_MAX) fail("need coherent host-visible memory");
    uint32_t heap = mp.memoryTypes[mt].heapIndex;
    printf("{\"bench\":\"expert-memory\",\"storage_range_bytes\":%u,"
           "\"allocation_limit_bytes\":%llu,\"heap_bytes\":%llu,",
           p.properties.limits.maxStorageBufferRange, (unsigned long long)m3.maxMemoryAllocationSize,
           (unsigned long long)mp.memoryHeaps[heap].size);
    if (reported)
        printf("\"budget_bytes\":%llu,\"usage_bytes\":%llu}\n",
               (unsigned long long)budget.heapBudget[heap], (unsigned long long)budget.heapUsage[heap]);
    else
        puts("\"budget_bytes\":null,\"usage_bytes\":null}");
    VkMemoryAllocateInfo alloc = {.sType=VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO,
        .allocationSize=req.size, .memoryTypeIndex=mt};
    VK(vkAllocateMemory(dev, &alloc, NULL, &ctx->memory));
    VK(vkBindBufferMemory(dev, ctx->buffer, ctx->memory, 0));
    void *mapped;
    VK(vkMapMemory(dev, ctx->memory, 0, VK_WHOLE_SIZE, 0, &mapped));
    ctx->d = mapped;
    VkMemoryPropertyFlags f = mp.memoryTypes[mt].propertyFlags;
    printf("{\"bench\":\"expert-replay\",\"scope\":\"%s\",\"weights\":\"%s\","
           "\"api\":\"%u.%u.%u\",\"weight_bytes\":%u,\"device_local\":%s,\"cached\":%s,"
           "\"subgroup\":%u,\"arithmetic\":%s,\"timestamp_bits\":%u}\n",
           native ? "native-apple" : "software-check",
           real ? "oq8e-layer0" : "fixture", VK_VERSION_MAJOR(p.properties.apiVersion),
           VK_VERSION_MINOR(p.properties.apiVersion), VK_VERSION_PATCH(p.properties.apiVersion),
           4*ROUTE, f & VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT ? "true" : "false",
           f & VK_MEMORY_PROPERTY_HOST_CACHED_BIT ? "true" : "false", sg.subgroupSize,
           ctx->has_subgroups ? "true" : "false", ctx->timestamps ? ctx->valid_bits : 0);
    VkDescriptorSetLayoutBinding bind = {.descriptorType=VK_DESCRIPTOR_TYPE_STORAGE_BUFFER,
        .descriptorCount=1, .stageFlags=VK_SHADER_STAGE_COMPUTE_BIT};
    VkDescriptorSetLayoutCreateInfo bl = {.sType=VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO,
        .bindingCount=1, .pBindings=&bind};
    VK(vkCreateDescriptorSetLayout(dev, &bl, NULL, &ctx->bindings));
    VkDescriptorPoolSize size = {VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, 1};
    VkDescriptorPoolCreateInfo dp = {.sType=VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO,
        .maxSets=1, .poolSizeCount=1, .pPoolSizes=&size};
    VK(vkCreateDescriptorPool(dev, &dp, NULL, &ctx->descriptors));
    VkDescriptorSetAllocateInfo ds = {.sType=VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO,
        .descriptorPool=ctx->descriptors, .descriptorSetCount=1, .pSetLayouts=&ctx->bindings};
    VK(vkAllocateDescriptorSets(dev, &ds, &ctx->set));
    VkDescriptorBufferInfo info = {ctx->buffer, 0, WORDS*4};
    VkWriteDescriptorSet write = {.sType=VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET, .dstSet=ctx->set,
        .descriptorCount=1, .descriptorType=VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, .pBufferInfo=&info};
    vkUpdateDescriptorSets(dev, 1, &write, 0, NULL);
    VkPipelineLayoutCreateInfo layout = {.sType=VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO,
        .setLayoutCount=1, .pSetLayouts=&ctx->bindings};
    VK(vkCreatePipelineLayout(dev, &layout, NULL, &ctx->layout));
    VkCommandPoolCreateInfo pool = {.sType=VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO, .queueFamilyIndex=family};
    VK(vkCreateCommandPool(dev, &pool, NULL, &ctx->pool));
    VkFenceCreateInfo fence = {.sType=VK_STRUCTURE_TYPE_FENCE_CREATE_INFO};
    VK(vkCreateFence(dev, &fence, NULL, &ctx->fence));
}

static void compile(struct Context *ctx, const char *path, int subgroup) {
    FILE *file = fopen(path, "rb");
    if (!file || fseek(file, 0, SEEK_END)) fail("shader unavailable");
    long bytes = ftell(file);
    if (bytes < 20 || bytes > 1<<20 || bytes % 4) fail("invalid SPIR-V length");
    rewind(file);
    uint32_t *data = malloc(bytes);
    if (!data || fread(data, 1, bytes, file) != (size_t)bytes) fail("shader read");
    fclose(file);
    VkShaderModuleCreateInfo sm = {.sType=VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO,
        .codeSize=(size_t)bytes, .pCode=data};
    VkShaderModule shader;
    VK(vkCreateShaderModule(ctx->device, &sm, NULL, &shader));
    free(data);
    for (uint32_t op=0; op<OPERATIONS; ++op) {
        if (subgroup && op != OP_FUSED && op != OP_DOWN && op != OP_DOWN_MIX) continue;
        VkSpecializationMapEntry entry = {0, 0, sizeof(op)};
        VkSpecializationInfo spec = {1, &entry, sizeof(op), &op};
        VkComputePipelineCreateInfo pipe = {.sType=VK_STRUCTURE_TYPE_COMPUTE_PIPELINE_CREATE_INFO,
            .stage={.sType=VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO,
                    .stage=VK_SHADER_STAGE_COMPUTE_BIT, .module=shader, .pName="main",
                    .pSpecializationInfo=&spec},
            .layout=ctx->layout};
        VkPipeline *out = subgroup ? ctx->subgroup : ctx->ops;
        VK(vkCreateComputePipelines(ctx->device, VK_NULL_HANDLE, 1, &pipe, NULL, out+op));
    }
    vkDestroyShaderModule(ctx->device, shader, NULL);
}

struct Plan {
    int count;
    uint32_t stages[MAX_DISPATCH];
};
static const struct Plan staged = {5, {OP_UP, OP_GATE, OP_SILU, OP_DOWN, OP_WEIGHTED}};
static const struct Plan fused = {3, {OP_FUSED, OP_DOWN, OP_WEIGHTED}};
static const struct Plan down_mix = {2, {OP_FUSED, OP_DOWN_MIX}};

struct Schedule {
    const char *name;
    const struct Plan *plan;
    int subgroup, waits;
    VkCommandBuffer commands[MAX_DISPATCH];
    struct Error error;
    double samples[REPS], gpu[GPU_REPS];
};

static void record(struct Context *ctx, struct Schedule *s, int profile) {
    const uint32_t groups[OPERATIONS] = {
        [OP_UP]=ACTIVE*HIDDEN, [OP_GATE]=ACTIVE*HIDDEN, [OP_SILU]=ACTIVE*HIDDEN/GROUP,
        [OP_DOWN]=ACTIVE*WIDTH, [OP_WEIGHTED]=WIDTH/GROUP, [OP_FUSED]=ACTIVE*HIDDEN,
        [OP_DOWN_MIX]=WIDTH,
    };
    VkCommandBufferAllocateInfo alloc = {.sType=VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO,
        .commandPool=ctx->pool, .level=VK_COMMAND_BUFFER_LEVEL_PRIMARY, .commandBufferCount=s->waits};
    VK(vkAllocateCommandBuffers(ctx->device, &alloc, s->commands));
    int count = s->plan->count;
    for (int i=0; i<count; ++i) {
        int k = s->waits == 1 ? 0 : i;
        VkCommandBuffer cb = s->commands[k];
        if (i == 0 || s->waits != 1) {
            VkCommandBufferBeginInfo begin = {.sType=VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO};
            VK(vkBeginCommandBuffer(cb, &begin));
            if (profile) {
                vkCmdResetQueryPool(cb, ctx->timestamps, 2*k, 2);
                vkCmdWriteTimestamp(cb, VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT, ctx->timestamps, 2*k);
            }
            vkCmdBindDescriptorSets(cb, VK_PIPELINE_BIND_POINT_COMPUTE, ctx->layout,
                                    0, 1, &ctx->set, 0, NULL);
        }
        uint32_t op = s->plan->stages[i];
        VkPipeline pipeline = s->subgroup && op != OP_WEIGHTED ? ctx->subgroup[op] : ctx->ops[op];
        vkCmdBindPipeline(cb, VK_PIPELINE_BIND_POINT_COMPUTE, pipeline);
        vkCmdDispatch(cb, groups[op], 1, 1);
        int last = i + 1 == count;
        VkMemoryBarrier barrier = {.sType=VK_STRUCTURE_TYPE_MEMORY_BARRIER,
            .srcAccessMask=VK_ACCESS_SHADER_WRITE_BIT,
            .dstAccessMask=last ? VK_ACCESS_HOST_READ_BIT : VK_ACCESS_SHADER_READ_BIT};
        vkCmdPipelineBarrier(cb, VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,
                             last ? VK_PIPELINE_STAGE_HOST_BIT : VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,
                             0, 1, &barrier, 0, NULL, 0, NULL);
        if (last || s->waits != 1) {
            if (profile)
                vkCmdWriteTimestamp(cb, VK_PIPELINE_STAGE_BOTTOM_OF_PIPE_BIT, ctx->timestamps, 2*k+1);
            VK(vkEndCommandBuffer(cb));
        }
    }
}

// Each pair spans one complete command buffer on the same queue. Summing
// intervals excludes the idle gaps between the separate host submissions.
static double command_us(struct Context *ctx, int count) {
    uint64_t ticks[2*MAX_DISPATCH];
    VK(vkGetQueryPoolResults(ctx->device, ctx->timestamps, 0, 2*count,
                             sizeof(ticks), ticks, sizeof(uint64_t),
                             VK_QUERY_RESULT_64_BIT | VK_QUERY_RESULT_WAIT_BIT));
    uint64_t mask = UINT64_MAX >> (64 - ctx->valid_bits);
    double total = 0;
    for (int k=0; k<count; ++k)
        total += ((ticks[2*k+1] - ticks[2*k]) & mask) * ctx->ns_per_tick;
    return total / 1000.0;
}

static double replay(struct Context *ctx, struct Schedule *s, const struct Reference *ref) {
    // Poison every scratch and result word before each submission chain. A
    // stale or absent store cannot masquerade as a successful repeat.
    memset(ctx->d + TMP_U, 0xff, 4*(WORDS-TMP_U));
    double start = us();
    for (int k=0; k<s->waits; ++k) {
        VkSubmitInfo submit = {.sType=VK_STRUCTURE_TYPE_SUBMIT_INFO,
            .commandBufferCount=1, .pCommandBuffers=s->commands+k};
        VK(vkResetFences(ctx->device, 1, &ctx->fence));
        VK(vkQueueSubmit(ctx->queue, 1, &submit, ctx->fence));
        VK(vkWaitForFences(ctx->device, 1, &ctx->fence, VK_TRUE, 10000000000ull));
    }
    double elapsed = us() - start;
    if (!(elapsed > 0)) fail("invalid time");
    verify(ctx->d, ref, s->plan != &staged, s->plan == &down_mix, &s->error);
    return elapsed;
}

static int order(const void *a, const void *b) {
    double x = *(const double *)a, y = *(const double *)b;
    return (x > y) - (x < y);
}

static void release(struct Context *ctx) {
    VkDevice dev = ctx->device;
    vkDestroyCommandPool(dev, ctx->pool, NULL);
    vkDestroyQueryPool(dev, ctx->timestamps, NULL);
    vkDestroyFence(dev, ctx->fence, NULL);
    for (int i=0; i<(int)OPERATIONS; ++i) {
        vkDestroyPipeline(dev, ctx->ops[i], NULL);
        vkDestroyPipeline(dev, ctx->subgroup[i], NULL);
    }
    vkDestroyPipelineLayout(dev, ctx->layout, NULL);
    vkDestroyDescriptorPool(dev, ctx->descriptors, NULL);
    vkDestroyDescriptorSetLayout(dev, ctx->bindings, NULL);
    vkUnmapMemory(dev, ctx->memory);
    vkDestroyBuffer(dev, ctx->buffer, NULL);
    vkFreeMemory(dev, ctx->memory, NULL);
    vkDestroyDevice(dev, NULL);
    vkDestroyInstance(ctx->instance, NULL);
}

int main(int argc, char **argv) {
    uint32_t one = 1;
    if (*(uint8_t *)&one != 1 || sizeof(float) != 4) fail("need little endian, FP32");
    if (argc != 5 || (strcmp(argv[1],"--check") && strcmp(argv[1],"--native")) ||
        (strcmp(argv[2],"fixture") && strcmp(argv[2],"oq8e")))
        fail("use run.sh --check|--native WORK [MODEL]");
    int native = !strcmp(argv[1],"--native");
    if (native && !getuid()) fail("run as an ordinary desktop user");
    int real = !strcmp(argv[2],"oq8e");
    struct Context ctx = {0};
    init(&ctx, native, real);
    weights(ctx.d, real);
    compile(&ctx, argv[3], 0);
    if (ctx.has_subgroups) compile(&ctx, argv[4], 1);
    struct Schedule runs[] = {
        {.name="separate", .plan=&staged, .waits=staged.count},
        {.name="recorded", .plan=&staged, .waits=1},
        {.name="fused", .plan=&fused, .waits=1},
        {.name="down-mix", .plan=&down_mix, .waits=1},
        {.name="fused-subgroup", .plan=&fused, .waits=1, .subgroup=1},
        {.name="down-mix-subgroup", .plan=&down_mix, .waits=1, .subgroup=1},
    };
    int count = ctx.has_subgroups ? 6 : 4;
    for (int i=0; i<count; ++i) record(&ctx, runs+i, 0);
    struct Reference ref;
    // Two independent input and route combinations catch accidental baking
    // of activations, expert slots or push constants into a reusable command.
    uint32_t original[WIDTH];
    for (unsigned trial=0; trial<2; ++trial) {
        set_input(ctx.d, trial);
        reference(ctx.d, &ref);
        for (int i=0; i<count; ++i) {
            replay(&ctx, runs+i, &ref);
            if (!i) memcpy(original, ctx.d+RESULT, sizeof(original));
            if (i == 1 && memcmp(original, ctx.d+RESULT, sizeof(original)))
                fail("batching changed bits with identical shader sequence");
        }
    }
    if (native) {
        // Equal representation in every order position and reversed blocks.
        for (int rep=0; rep<REPS; ++rep)
            for (int j=0; j<count; ++j) {
                int idx = (rep/count) % 2 ? count-1-j : j;
                int i = (rep + idx) % count;
                runs[i].samples[rep] = replay(&ctx, runs+i, &ref);
                if (i <= 1 && memcmp(original, ctx.d+RESULT, sizeof(original)))
                    fail("nonrepeatable control");
            }
    }
    if (ctx.timestamps) {
        // Collect device intervals in a separate pass. The main latency
        // samples never pay for timestamp commands or query readback.
        for (int i=0; i<count; ++i) record(&ctx, runs+i, 1);
        for (int rep=0; rep<(native ? GPU_REPS : 1); ++rep)
            for (int j=0; j<count; ++j) {
                int i = (rep+j) % count;
                replay(&ctx, runs+i, &ref);
                runs[i].gpu[rep] = command_us(&ctx, runs[i].waits);
                if (i <= 1 && memcmp(original, ctx.d+RESULT, sizeof(original)))
                    fail("profiling changed control output");
            }
    }
    for (int i=0; i<count; ++i) {
        struct Schedule *s = runs+i;
        int combined = s->plan == &down_mix;
        printf("{\"bench\":\"expert-block\",\"schedule\":\"%s\",\"dispatches\":%d,\"waits\":%d,"
               "\"down_reductions\":%u,\"down_scratch_bytes\":%u,"
               "\"correct\":true,\"max_rel_l2\":%.9g,\"max_peak_ratio\":%.9g",
               s->name, s->plan->count, s->waits, combined ? WIDTH : WIDTH*ACTIVE,
               combined ? 0u : 4u*WIDTH*ACTIVE, s->error.rel_l2, s->error.peak);
        if (native) {
            printf(",\"samples_us\":[");
            for (int k=0; k<REPS; ++k) printf("%s%.3f", k ? "," : "", s->samples[k]);
            qsort(s->samples, REPS, sizeof(double), order);
            printf("],\"median_us\":%.3f", (s->samples[REPS/2-1]+s->samples[REPS/2])/2);
            if (ctx.timestamps) {
                printf(",\"gpu_command_samples_us\":[");
                for (int k=0; k<GPU_REPS; ++k) printf("%s%.3f", k ? "," : "", s->gpu[k]);
                qsort(s->gpu, GPU_REPS, sizeof(double), order);
                printf("],\"gpu_command_median_us\":%.3f", (s->gpu[GPU_REPS/2-1]+s->gpu[GPU_REPS/2])/2);
            }
        }
        puts("}");
    }
    release(&ctx);
    return 0;
}
