// SPDX-License-Identifier: EUPL-1.2
#include "panel.hpp"
#include <vulkan/vulkan.h>
#include <cstring>
#include <fstream>

// Standalone compute probe. Requires a reviewed, locally compiled q4.comp.
// No device is opened by Studio and no fallback changes the requested type.
namespace {
void check(VkResult rc){
    if(rc!=VK_SUCCESS) throw std::runtime_error("Vulkan error "+std::to_string(rc));
}
template<class T> T info(VkStructureType type){ T value{}; value.sType=type; return value; }

struct Probe {
    VkInstance instance{};
    VkDevice device{};
    VkQueue queue{};
    VkBuffer buffer{};
    VkDeviceMemory memory{};
    void* mapped{};
    VkDescriptorSetLayout layout{};
    VkPipelineLayout pipelineLayout{};
    VkShaderModule shader{};
    VkPipeline pipeline{};
    VkDescriptorPool pool{};
    VkDescriptorSet set{};
    VkCommandPool commands{};
    VkCommandBuffer command{};
    VkFence fence{};
    std::uint32_t family{};
    Probe()=default;
    Probe(const Probe&)=delete;
    Probe& operator=(const Probe&)=delete;
    ~Probe(){
        if(device){
            vkDeviceWaitIdle(device);
            vkDestroyFence(device,fence,nullptr);
            vkDestroyCommandPool(device,commands,nullptr);
            vkDestroyDescriptorPool(device,pool,nullptr);
            vkDestroyPipeline(device,pipeline,nullptr);
            vkDestroyShaderModule(device,shader,nullptr);
            vkDestroyPipelineLayout(device,pipelineLayout,nullptr);
            vkDestroyDescriptorSetLayout(device,layout,nullptr);
            if(mapped) vkUnmapMemory(device,memory);
            vkDestroyBuffer(device,buffer,nullptr);
            vkFreeMemory(device,memory,nullptr);
            vkDestroyDevice(device,nullptr);
        }
        vkDestroyInstance(instance,nullptr);
    }
    void open(bool cpu){
        auto ic=info<VkInstanceCreateInfo>(VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO);
        check(vkCreateInstance(&ic,nullptr,&instance));
        std::uint32_t count=0;
        check(vkEnumeratePhysicalDevices(instance,&count,nullptr));
        std::vector<VkPhysicalDevice> devices(count);
        check(vkEnumeratePhysicalDevices(instance,&count,devices.data()));
        for(auto physical:devices){
            VkPhysicalDeviceProperties props{};
            vkGetPhysicalDeviceProperties(physical,&props);
            bool gpu=props.deviceType==VK_PHYSICAL_DEVICE_TYPE_INTEGRATED_GPU ||
                     props.deviceType==VK_PHYSICAL_DEVICE_TYPE_DISCRETE_GPU;
            if(cpu ? props.deviceType!=VK_PHYSICAL_DEVICE_TYPE_CPU : !gpu) continue;
            vkGetPhysicalDeviceQueueFamilyProperties(physical,&count,nullptr);
            std::vector<VkQueueFamilyProperties> families(count);
            vkGetPhysicalDeviceQueueFamilyProperties(physical,&count,families.data());
            for(family=0;family<count;++family)
                if(families[family].queueFlags & VK_QUEUE_COMPUTE_BIT) break;
            if(family==count) continue;
            std::cerr<<"Vulkan device: "<<props.deviceName<<" driver "<<props.driverVersion<<'\n';
            float priority=1;
            auto qc=info<VkDeviceQueueCreateInfo>(VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO);
            qc.queueFamilyIndex=family; qc.queueCount=1; qc.pQueuePriorities=&priority;
            auto dc=info<VkDeviceCreateInfo>(VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO);
            dc.queueCreateInfoCount=1; dc.pQueueCreateInfos=&qc;
            check(vkCreateDevice(physical,&dc,nullptr,&device));
            vkGetDeviceQueue(device,family,0,&queue);
            auto bc=info<VkBufferCreateInfo>(VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO);
            bc.size=sizeof(panel::Buffer); bc.usage=VK_BUFFER_USAGE_STORAGE_BUFFER_BIT;
            check(vkCreateBuffer(device,&bc,nullptr,&buffer));
            VkMemoryRequirements req{};
            vkGetBufferMemoryRequirements(device,buffer,&req);
            VkPhysicalDeviceMemoryProperties mem{};
            vkGetPhysicalDeviceMemoryProperties(physical,&mem);
            const VkMemoryPropertyFlags flags=VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT|VK_MEMORY_PROPERTY_HOST_COHERENT_BIT;
            for(unsigned i=0;i<mem.memoryTypeCount;++i){
                if(!(req.memoryTypeBits&(1u<<i)) || (mem.memoryTypes[i].propertyFlags&flags)!=flags) continue;
                auto alloc=info<VkMemoryAllocateInfo>(VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO);
                alloc.allocationSize=req.size; alloc.memoryTypeIndex=i;
                check(vkAllocateMemory(device,&alloc,nullptr,&memory));
                check(vkBindBufferMemory(device,buffer,memory,0));
                check(vkMapMemory(device,memory,0,bc.size,0,&mapped));
                return;
            }
            throw std::runtime_error("no host-visible coherent storage");
        }
        throw std::runtime_error("requested Vulkan device type not found");
    }
    void prepare(const char* path){
        std::ifstream file(path,std::ios::binary|std::ios::ate);
        const auto size=static_cast<std::streamoff>(file.tellg());
        if(size<20 || size>1024*1024 || size%4) throw std::runtime_error("invalid shader length");
        std::vector<std::uint32_t> code(size/4);
        if(!file.seekg(0).read(reinterpret_cast<char*>(code.data()),size) || code.front()!=0x07230203u)
            throw std::runtime_error("invalid SPIR-V module");
        auto sc=info<VkShaderModuleCreateInfo>(VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO);
        sc.codeSize=size; sc.pCode=code.data();
        check(vkCreateShaderModule(device,&sc,nullptr,&shader));
        VkDescriptorSetLayoutBinding binding{0,VK_DESCRIPTOR_TYPE_STORAGE_BUFFER,1,VK_SHADER_STAGE_COMPUTE_BIT,nullptr};
        auto lc=info<VkDescriptorSetLayoutCreateInfo>(VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO);
        lc.bindingCount=1; lc.pBindings=&binding;
        check(vkCreateDescriptorSetLayout(device,&lc,nullptr,&layout));
        auto pl=info<VkPipelineLayoutCreateInfo>(VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO);
        pl.setLayoutCount=1; pl.pSetLayouts=&layout;
        check(vkCreatePipelineLayout(device,&pl,nullptr,&pipelineLayout));
        auto pc=info<VkComputePipelineCreateInfo>(VK_STRUCTURE_TYPE_COMPUTE_PIPELINE_CREATE_INFO);
        pc.stage.sType=VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO;
        pc.stage.stage=VK_SHADER_STAGE_COMPUTE_BIT; pc.stage.module=shader; pc.stage.pName="main";
        pc.layout=pipelineLayout;
        check(vkCreateComputePipelines(device,VK_NULL_HANDLE,1,&pc,nullptr,&pipeline));
        VkDescriptorPoolSize ps{VK_DESCRIPTOR_TYPE_STORAGE_BUFFER,1};
        auto dp=info<VkDescriptorPoolCreateInfo>(VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO);
        dp.maxSets=1; dp.poolSizeCount=1; dp.pPoolSizes=&ps;
        check(vkCreateDescriptorPool(device,&dp,nullptr,&pool));
        auto ds=info<VkDescriptorSetAllocateInfo>(VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO);
        ds.descriptorPool=pool; ds.descriptorSetCount=1; ds.pSetLayouts=&layout;
        check(vkAllocateDescriptorSets(device,&ds,&set));
        VkDescriptorBufferInfo range{buffer,0,sizeof(panel::Buffer)};
        auto write=info<VkWriteDescriptorSet>(VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET);
        write.dstSet=set; write.descriptorCount=1; write.descriptorType=VK_DESCRIPTOR_TYPE_STORAGE_BUFFER;
        write.pBufferInfo=&range;
        vkUpdateDescriptorSets(device,1,&write,0,nullptr);
        auto cp=info<VkCommandPoolCreateInfo>(VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO);
        cp.queueFamilyIndex=family;
        check(vkCreateCommandPool(device,&cp,nullptr,&commands));
        auto cb=info<VkCommandBufferAllocateInfo>(VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO);
        cb.commandPool=commands; cb.commandBufferCount=1; cb.level=VK_COMMAND_BUFFER_LEVEL_PRIMARY;
        check(vkAllocateCommandBuffers(device,&cb,&command));
        auto fc=info<VkFenceCreateInfo>(VK_STRUCTURE_TYPE_FENCE_CREATE_INFO);
        check(vkCreateFence(device,&fc,nullptr,&fence));
    }
    void run(unsigned tokens,const char* kind){
        auto original=panel::fixture(tokens);
        std::memcpy(mapped,original.data(),sizeof(original));
        check(vkResetCommandPool(device,commands,0));
        check(vkResetFences(device,1,&fence));
        auto begin=info<VkCommandBufferBeginInfo>(VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO);
        check(vkBeginCommandBuffer(command,&begin));
        vkCmdBindPipeline(command,VK_PIPELINE_BIND_POINT_COMPUTE,pipeline);
        vkCmdBindDescriptorSets(command,VK_PIPELINE_BIND_POINT_COMPUTE,pipelineLayout,0,1,&set,0,nullptr);
        vkCmdDispatch(command,(panel::rows*tokens+31)/32,1,1);
        auto barrier=info<VkMemoryBarrier>(VK_STRUCTURE_TYPE_MEMORY_BARRIER);
        barrier.srcAccessMask=VK_ACCESS_SHADER_WRITE_BIT; barrier.dstAccessMask=VK_ACCESS_HOST_READ_BIT;
        vkCmdPipelineBarrier(command,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,VK_PIPELINE_STAGE_HOST_BIT,
                             0,1,&barrier,0,nullptr,0,nullptr);
        check(vkEndCommandBuffer(command));
        auto submit=info<VkSubmitInfo>(VK_STRUCTURE_TYPE_SUBMIT_INFO);
        submit.commandBufferCount=1; submit.pCommandBuffers=&command;
        auto start=panel::Clock::now();
        check(vkQueueSubmit(queue,1,&submit,fence));
        check(vkWaitForFences(device,1,&fence,VK_TRUE,30000000000ull));
        auto ms=panel::elapsed(start);
        panel::Buffer result;
        std::memcpy(result.data(),mapped,sizeof(result));
        panel::verify(original,result,"Vulkan",kind,ms);
    }
};
}
int main(int argc,char** argv){
    if(argc!=3 || (std::string(argv[2])!="cpu" && std::string(argv[2])!="gpu")) return 2;
    try{
        Probe p;
        p.open(std::string(argv[2])=="cpu");
        p.prepare(argv[1]);
        for(unsigned n : {1u,panel::tokens}) p.run(n,argv[2]);
    }catch(const std::exception& e){ std::cerr<<e.what()<<'\n'; return 1; }
}
