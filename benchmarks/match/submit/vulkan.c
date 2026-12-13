// SPDX-License-Identifier: MIT
#define _POSIX_C_SOURCE 200809L
#define PORTABLE_VULKAN 1
#include <vulkan/vulkan.h>
#include "harness.h"
#include "spirv.h"
#ifndef MATCH_TILES
#define MATCH_TILES 1
#endif

#define VK(call) do { VkResult code_=(call); if (code_!=VK_SUCCESS) { \
    fprintf(stderr,"%s returned %d\n", #call, code_); fail("Vulkan"); \
} } while (0)

struct Device {
    VkInstance instance;
    VkDevice logical;
    VkQueue queue;
    VkCommandPool pool;
    VkCommandBuffer cmd[STEPS];
    VkFence fence[STEPS];
    VkQueryPool times;
    unsigned valid_bits;
    double period;
    VkDeviceMemory memory;
    VkBuffer buffer;
    VkDescriptorPool descriptors;
    VkDescriptorSetLayout bindings;
    VkDescriptorSet set;
    VkPipelineLayout layout;
    VkPipeline kernel;
};

static VkPhysicalDevice pick_gpu(VkInstance instance, bool software) {
    uint32_t count=0;
    VK(vkEnumeratePhysicalDevices(instance,&count,NULL));
    if (!count) fail("no Vulkan devices");
    VkPhysicalDevice *devices=calloc(count,sizeof(*devices)), selected=VK_NULL_HANDLE;
    if (!devices) fail("Vulkan device list");
    VK(vkEnumeratePhysicalDevices(instance,&count,devices));
    for (uint32_t i=0; i<count; ++i) {
        VkPhysicalDeviceProperties p;
        vkGetPhysicalDeviceProperties(devices[i],&p);
        const bool apple=p.deviceType==VK_PHYSICAL_DEVICE_TYPE_INTEGRATED_GPU &&
                         (p.vendorID==0x106b || strstr(p.deviceName,"Apple"));
        if (software ? p.deviceType==VK_PHYSICAL_DEVICE_TYPE_CPU : apple) {
            if (selected) fail("multiple matching devices, select one ICD");
            selected=devices[i];
        }
    }
    free(devices);
    if (!selected) fail(software ? "no CPU Vulkan ICD" : "no integrated Apple Vulkan GPU");
    return selected;
}

static uint32_t pick_queue(Device *d, VkPhysicalDevice physical) {
    uint32_t count=0, chosen=UINT32_MAX;
    vkGetPhysicalDeviceQueueFamilyProperties(physical,&count,NULL);
    VkQueueFamilyProperties *families=calloc(count,sizeof(*families));
    if (!families) fail("queue family list");
    vkGetPhysicalDeviceQueueFamilyProperties(physical,&count,families);
    for (uint32_t i=0; i<count; ++i) {
        if (!families[i].queueCount || !(families[i].queueFlags & VK_QUEUE_COMPUTE_BIT)) continue;
        if (chosen==UINT32_MAX || families[i].timestampValidBits>d->valid_bits) {
            chosen=i;
            d->valid_bits=families[i].timestampValidBits;
        }
    }
    free(families);
    if (chosen==UINT32_MAX) fail("no compute queue family");
    return chosen;
}

static void map_storage(Device *d, VkPhysicalDevice physical, Info *info) {
    const VkBufferCreateInfo buffer={.sType=VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO,
        .size=MATCH_TILES*allocation(MAX_BYTES/4), .usage=VK_BUFFER_USAGE_STORAGE_BUFFER_BIT,
        .sharingMode=VK_SHARING_MODE_EXCLUSIVE};
    VK(vkCreateBuffer(d->logical,&buffer,NULL,&d->buffer));
    VkMemoryRequirements req;
    vkGetBufferMemoryRequirements(d->logical,d->buffer,&req);
    VkPhysicalDeviceMemoryProperties mem;
    vkGetPhysicalDeviceMemoryProperties(physical,&mem);
    const uint32_t needed=VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT | VK_MEMORY_PROPERTY_HOST_COHERENT_BIT;
    int best=-1;
    uint32_t index=UINT32_MAX;
    for (uint32_t i=0; i<mem.memoryTypeCount; ++i) {
        const uint32_t flags=mem.memoryTypes[i].propertyFlags;
        if (!(req.memoryTypeBits & (1u<<i)) || (flags & needed)!=needed) continue;
        int score=2*!!(flags & VK_MEMORY_PROPERTY_HOST_CACHED_BIT) +
                     !!(flags & VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT);
        if (score>best) {
            best=score;
            index=i;
            info->memory_flags=flags;
        }
    }
    if (index==UINT32_MAX) fail("no host-visible coherent Vulkan storage");
    const VkMemoryAllocateInfo memory={.sType=VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO,
        .memoryTypeIndex=index, .allocationSize=req.size};
    VK(vkAllocateMemory(d->logical,&memory,NULL,&d->memory));
    VK(vkBindBufferMemory(d->logical,d->buffer,d->memory,0));
    void *address=NULL;
    VK(vkMapMemory(d->logical,d->memory,0,VK_WHOLE_SIZE,0,&address));
    info->mapping=address;
}

static void prepare_pipeline(Device *d) {
    const VkDescriptorSetLayoutBinding binding={.binding=0, .descriptorType=VK_DESCRIPTOR_TYPE_STORAGE_BUFFER,
        .descriptorCount=1, .stageFlags=VK_SHADER_STAGE_COMPUTE_BIT};
    const VkDescriptorSetLayoutCreateInfo set={.sType=VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO,
        .bindingCount=1, .pBindings=&binding};
    VK(vkCreateDescriptorSetLayout(d->logical,&set,NULL,&d->bindings));
    const VkDescriptorPoolSize size={.type=VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, .descriptorCount=1};
    const VkDescriptorPoolCreateInfo pool={.sType=VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO,
        .maxSets=1, .poolSizeCount=1, .pPoolSizes=&size};
    VK(vkCreateDescriptorPool(d->logical,&pool,NULL,&d->descriptors));
    const VkDescriptorSetAllocateInfo alloc={.sType=VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO,
        .descriptorPool=d->descriptors, .descriptorSetCount=1, .pSetLayouts=&d->bindings};
    VK(vkAllocateDescriptorSets(d->logical,&alloc,&d->set));
    const VkDescriptorBufferInfo storage={.buffer=d->buffer, .range=MATCH_TILES*allocation(MAX_BYTES/4)};
    const VkWriteDescriptorSet write={.sType=VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET,
        .dstSet=d->set, .dstBinding=0, .descriptorCount=1,
        .descriptorType=VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, .pBufferInfo=&storage};
    vkUpdateDescriptorSets(d->logical,1,&write,0,NULL);
    const VkPushConstantRange range={.stageFlags=VK_SHADER_STAGE_COMPUTE_BIT, .size=sizeof(Params)};
    const VkPipelineLayoutCreateInfo layout={.sType=VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO,
        .setLayoutCount=1, .pSetLayouts=&d->bindings, .pushConstantRangeCount=1, .pPushConstantRanges=&range};
    VK(vkCreatePipelineLayout(d->logical,&layout,NULL,&d->layout));
    const VkShaderModuleCreateInfo source={.sType=VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO,
        .codeSize=sizeof(shader), .pCode=shader};
    VkShaderModule module;
    VK(vkCreateShaderModule(d->logical,&source,NULL,&module));
    const VkComputePipelineCreateInfo compute={.sType=VK_STRUCTURE_TYPE_COMPUTE_PIPELINE_CREATE_INFO,
        .stage={.sType=VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO,
                .stage=VK_SHADER_STAGE_COMPUTE_BIT, .module=module, .pName="main"},
        .layout=d->layout};
    VK(vkCreateComputePipelines(d->logical,VK_NULL_HANDLE,1,&compute,NULL,&d->kernel));
    vkDestroyShaderModule(d->logical,module,NULL);
}

static Device *open_device(Info *info, bool software, bool queries) {
    static Device device;
    Device *d=&device;
    const VkApplicationInfo app={.sType=VK_STRUCTURE_TYPE_APPLICATION_INFO,
        .apiVersion=VK_API_VERSION_1_1};
    VkInstanceCreateInfo instance={.sType=VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO, .pApplicationInfo=&app};
#ifdef __APPLE__
    const char *enumeration=VK_KHR_PORTABILITY_ENUMERATION_EXTENSION_NAME;
    instance.flags=VK_INSTANCE_CREATE_ENUMERATE_PORTABILITY_BIT_KHR;
    instance.enabledExtensionCount=1;
    instance.ppEnabledExtensionNames=&enumeration;
    info->backend="vulkan-macos";
#else
    info->backend="vulkan";
#endif
    VK(vkCreateInstance(&instance,NULL,&d->instance));
    VkPhysicalDevice physical=pick_gpu(d->instance,software);
    VkPhysicalDeviceProperties p;
    vkGetPhysicalDeviceProperties(physical,&p);
    if (p.apiVersion<VK_API_VERSION_1_1 || p.limits.maxStorageBufferRange<MATCH_TILES*allocation(MAX_BYTES/4)
        || p.limits.maxComputeWorkGroupCount[0]<MAX_BYTES/4/LANES
        || p.limits.maxComputeWorkGroupSize[0]<LANES || p.limits.maxComputeWorkGroupInvocations<LANES)
        fail("Vulkan 1.1 or storage/compute limit");
    const uint32_t family=pick_queue(d,physical);
    d->period=p.limits.timestampPeriod;
    if (queries && (!d->valid_bits || d->valid_bits>64 || !(d->period>0)))
        fail("timestamp queries unavailable, omit --queries");
    info->device=software ? "software" : "apple-integrated";
    info->valid_bits=d->valid_bits;
    info->ns_per_tick=d->valid_bits ? d->period : 0;
    info->timestamps=queries;

    const float priority=1.0f;
    const VkDeviceQueueCreateInfo queue={.sType=VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO,
        .queueFamilyIndex=family, .queueCount=1, .pQueuePriorities=&priority};
    VkDeviceCreateInfo logical={.sType=VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO,
        .queueCreateInfoCount=1, .pQueueCreateInfos=&queue};
#ifdef __APPLE__
    const char *subset="VK_KHR_portability_subset";
    logical.enabledExtensionCount=1;
    logical.ppEnabledExtensionNames=&subset;
#endif
    VK(vkCreateDevice(physical,&logical,NULL,&d->logical));
    vkGetDeviceQueue(d->logical,family,0,&d->queue);
    map_storage(d,physical,info);
    prepare_pipeline(d);
    const VkCommandPoolCreateInfo pool={.sType=VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO,
        .queueFamilyIndex=family};
    VK(vkCreateCommandPool(d->logical,&pool,NULL,&d->pool));
    const VkCommandBufferAllocateInfo cmd={.sType=VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO,
        .commandPool=d->pool, .level=VK_COMMAND_BUFFER_LEVEL_PRIMARY, .commandBufferCount=STEPS};
    VK(vkAllocateCommandBuffers(d->logical,&cmd,d->cmd));
    const VkFenceCreateInfo fence={.sType=VK_STRUCTURE_TYPE_FENCE_CREATE_INFO};
    for (unsigned i=0; i<STEPS; ++i) VK(vkCreateFence(d->logical,&fence,NULL,&d->fence[i]));
    if (queries) {
        const VkQueryPoolCreateInfo times={.sType=VK_STRUCTURE_TYPE_QUERY_POOL_CREATE_INFO,
            .queryType=VK_QUERY_TYPE_TIMESTAMP, .queryCount=2*STEPS};
        VK(vkCreateQueryPool(d->logical,&times,NULL,&d->times));
    }
    return d;
}

static void close_device(Device *d) {
    // Every submitted command already has a successful fence wait.
    for (unsigned i=0; i<STEPS; ++i) vkDestroyFence(d->logical,d->fence[i],NULL);
    vkDestroyCommandPool(d->logical,d->pool,NULL);
    vkDestroyQueryPool(d->logical,d->times,NULL);
    vkDestroyPipeline(d->logical,d->kernel,NULL);
    vkDestroyPipelineLayout(d->logical,d->layout,NULL);
    vkDestroyDescriptorPool(d->logical,d->descriptors,NULL);
    vkDestroyDescriptorSetLayout(d->logical,d->bindings,NULL);
    vkUnmapMemory(d->logical,d->memory);
    vkDestroyBuffer(d->logical,d->buffer,NULL);
    vkFreeMemory(d->logical,d->memory,NULL);
    vkDestroyDevice(d->logical,NULL);
    vkDestroyInstance(d->instance,NULL);
}

static void record(Device *d, enum Mode mode, Params p, unsigned ncmd) {
    VK(vkResetCommandPool(d->logical,d->pool,0));
    if (ncmd) VK(vkResetFences(d->logical,ncmd,d->fence));
    const VkCommandBufferBeginInfo begin={.sType=VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO,
        .flags=VK_COMMAND_BUFFER_USAGE_ONE_TIME_SUBMIT_BIT};
    // Queue submission makes earlier coherent CPU stores available. After every
    // dispatch, make writes visible to both consumers, including a prefix drain.
    const VkMemoryBarrier writes={.sType=VK_STRUCTURE_TYPE_MEMORY_BARRIER,
        .srcAccessMask=VK_ACCESS_SHADER_WRITE_BIT,
        .dstAccessMask=VK_ACCESS_SHADER_READ_BIT | VK_ACCESS_HOST_READ_BIT};
    for (unsigned step=0; step<STEPS; ++step) {
        const unsigned index=mode==BATCH ? 0 : step;
        const VkCommandBuffer cb=d->cmd[index];
        if (!step || mode!=BATCH) {
            VK(vkBeginCommandBuffer(cb,&begin));
            if (d->times) {
                vkCmdResetQueryPool(cb,d->times,2*index,2);
                vkCmdWriteTimestamp(cb,VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT,d->times,2*index);
            }
        }
        p.step=step;
        vkCmdBindPipeline(cb,VK_PIPELINE_BIND_POINT_COMPUTE,d->kernel);
        vkCmdBindDescriptorSets(cb,VK_PIPELINE_BIND_POINT_COMPUTE,d->layout,0,1,&d->set,0,NULL);
        vkCmdPushConstants(cb,d->layout,VK_SHADER_STAGE_COMPUTE_BIT,0,sizeof(p),&p);
        vkCmdDispatch(cb,(p.stride-2*GUARD)/LANES,1,1);
        vkCmdPipelineBarrier(cb,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,
                             VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT | VK_PIPELINE_STAGE_HOST_BIT,
                             0,1,&writes,0,NULL,0,NULL);
        if (step+1==STEPS || mode!=BATCH) {
            if (d->times)
                vkCmdWriteTimestamp(cb,VK_PIPELINE_STAGE_BOTTOM_OF_PIPE_BIT,d->times,2*index+1);
            VK(vkEndCommandBuffer(cb));
        }
    }
}

static void read_timestamps(Device *d, unsigned ncmd, Timing *t) {
    uint64_t stamps[STEPS*2];
    VK(vkGetQueryPoolResults(d->logical,d->times,0,2*ncmd,
                             2*ncmd*sizeof(*stamps),stamps,sizeof(*stamps),VK_QUERY_RESULT_64_BIT));
    const uint64_t mask=UINT64_MAX >> (64-d->valid_bits);
    if (d->valid_bits<64 && t->host >= (double)(mask+1)*d->period)
        fail("timestamp interval could have wrapped multiple times");
    for (unsigned i=0; i<ncmd; ++i) {
        uint64_t diff=(stamps[2*i+1]-stamps[2*i]) & mask;
        t->sum+=(uint64_t)(diff*d->period + 0.5);
    }
    uint64_t span=(stamps[2*ncmd-1]-stamps[0]) & mask;
    t->span=(uint64_t)(span*d->period + 0.5);
    t->gpu_valid=true;
}

static void drain(Device *d, unsigned first, unsigned count) {
    if (!count) return;
    VK(vkWaitForFences(d->logical,count,d->fence+first,VK_TRUE,UINT64_C(10000000000)));
}

static Timing dispatch_chain(Device *d, enum Mode mode, Params p, unsigned count) {
    Timing t={0};
    const unsigned ncmd=mode==BATCH ? 1 : count;
    const uint64_t cpu=thread_now(), start=now();
    record(d,mode,p,ncmd);
    t.encode=now()-start;
    for (unsigned i=0; i<ncmd; ++i) {
        const VkSubmitInfo info={.sType=VK_STRUCTURE_TYPE_SUBMIT_INFO,
            .commandBufferCount=1, .pCommandBuffers=d->cmd+i};
        uint64_t begin=now();
        VkResult status=vkQueueSubmit(d->queue,1,&info,d->fence[i]);
        t.submit+=now()-begin;
        if (status!=VK_SUCCESS) {
            if (mode==FINAL && status!=VK_ERROR_DEVICE_LOST) drain(d,0,i);
            fail("queue submit failed");
        }
        if (mode==MANY || i+1==ncmd) {
            begin=now();
            if (mode==MANY) drain(d,i,1);
            else drain(d,0,ncmd);
            t.wait+=now()-begin;
        }
    }
    t.host=now()-start;
    t.thread=thread_now()-cpu;
    for (unsigned i=0; i<ncmd; ++i) VK(vkGetFenceStatus(d->logical,d->fence[i]));
    if (ncmd && d->times) read_timestamps(d,ncmd,&t);
    return t;
}

int main(int argc, char **argv) { return execute(argc,argv); }
